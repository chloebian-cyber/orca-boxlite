#!/usr/bin/env python3
"""BoxLite for Orca. POSIX, Python 3.10+, standard library only."""
from __future__ import annotations

import sys
if sys.platform == "win32" or sys.version_info < (3, 10):
    sys.exit("BoxLite for Orca requires macOS or Linux with Python 3.10+.")

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import signal
import subprocess as sp
import tempfile
import time

VERSION = "0.2.0"
HOME = Path.home()
ROOT = HOME / ".local" / "share" / "boxlite-orca"
STATE = ROOT / "instances"
CONFIG = ROOT / "settings.json"
API = "https://api.boxlite.ai"
PROJECT = "/workspace/orca"
MAX_PACK = 80 * 1024 * 1024
MODES = ("create", "suspend", "resume", "destroy")
ID = r"[a-zA-Z0-9][a-zA-Z0-9_-]{4,127}"
SAFE = r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}"
NAME = r"orca-[a-f0-9]{20}"
SHA = r"[0-9a-fA-F]{40}"
SECURE = ("HOME", "USER", "LOGNAME", "TMPDIR", "LANG", "LC_ALL",
          "SYSTEMROOT", "SSL_CERT_FILE", "SSL_CERT_DIR", "XDG_RUNTIME_DIR")
ENV = {k:os.environ[k] for k in SECURE if k in os.environ}
ENV["HOME"] = str(HOME)
ENV["PATH"] = os.pathsep.join(dict.fromkeys(
    [p for p in os.environ.get("PATH","").split(os.pathsep) if os.path.isabs(p)]
    + [str(HOME/".local/bin"), "/opt/homebrew/bin","/usr/local/bin","/usr/bin","/bin"]))
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
           GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", NO_COLOR="1")


class Error(Exception):
    pass


def require(check, message):
    if not check:
        raise Error(message)


def log(*args):
    print("[BoxLite]", *args, file=sys.stderr, flush=True)


def folder(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    st = path.lstat()
    require(not path.is_symlink() and path.is_dir() and st.st_uid == os.getuid()
            and not st.st_mode & 0o077, f"Need a private, owner-only directory: {path}")
    return path


def private(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_uid == os.getuid()
            and not path.stat().st_mode & 0o077, f"Unsafe or missing local file: {path}")
    return path


def write(path, value):
    # Atomic replacement keeps recovery metadata intact if a recipe is cancelled.
    if not isinstance(value, bytes):
        value = (json.dumps(value, ensure_ascii=False, sort_keys=True)+"\n").encode()
    tmp = tempfile.NamedTemporaryFile(dir=path.parent,delete=False)
    try:
        with tmp:
            tmp.write(value)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name,path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def read(path):
    return json.loads(private(path).read_text(encoding="utf-8"))


def executable(cmd):
    loc = shutil.which(cmd, path=ENV["PATH"])
    require(loc and os.path.isabs(loc), f"Missing {cmd}. Install it before setup.")
    return os.path.abspath(loc)


def run(cmd, label, *, timeout=120, data=None, stdout=sp.PIPE, missing=False):
    try:
        p = sp.run(list(map(str,cmd)),input=data, stdin=sp.DEVNULL if data is None else None,
                   cwd=ROOT,env=ENV,stdout=stdout,stderr=sp.PIPE,timeout=timeout)
    except sp.TimeoutExpired:
        raise Error(f"{label} timed out. Check the BoxLite console before retrying.") from None
    if p.returncode:
        msg = p.stderr.decode("utf8","replace").lower()
        if missing and "no such box:" in msg:
            return None
        hint = ""
        for terms,text in [
            (("unauthorized","not logged in","invalid api key","401"),"Check BoxLite context login."),
            (("quota", "concurrency","limit exceeded","insufficient"),"Check balance and plan limits."),
            (("host key verification failed","host identification has changed"),"SSH host key mismatch. Stop and verify the VM identity."),
            (("permission denied","publickey"),"Check access and the SSH identity."),
            (("not found","authentication failed","could not read username"),"Check the commit and repository access."),
            (("unrecognized","unexpected argument","unknown option"),"Check the BoxLite CLI version."),
            (("could not resolve","timed out","refused"),"Check network connectivity.")
        ]:
            if any(term in msg for term in terms):
                hint = text
                break
        # Do not echo subprocess logs. They may contain credentials, environment or private URLs.
        raise Error(f"{label} failed (exit {p.returncode}). {hint}".strip())
    return p.stdout or b""


def text(cmd, label, **kw):
    b = run(cmd,label,**kw)
    return None if b is None else b.decode("utf-8","replace").strip()


def settings():
    require(CONFIG.is_file(),"Run python3 -I boxlite_orca.py install first.")
    cfg = read(CONFIG)
    require(cfg["version"] == VERSION, "Run install again using this version.")
    require(re.fullmatch(SAFE,cfg["context"]), "Invalid context.")
    require(os.path.isabs(cfg["cli"]) and os.access(cfg["cli"],os.X_OK),
            "BoxLite CLI moved. Re-run install.")
    return cfg


def cli(cfg,*args,**kw):
    return text([cfg["cli"],"--context",cfg["context"],*args],
                "boxlite "+" ".join(args[:1]), **kw)


def login(cfg):
    output=cli(cfg,"auth","status",timeout=25)
    require(re.search(r"(?im)^Logged in to:\s*https://api\.boxlite\.ai/?\s*$",output),
            "Use a saved BoxLite Cloud login. Run boxlite --context "+cfg["context"]
            +" auth login --url "+API+" --method api-key")


def check(cfg):
    for cmd in ("ssh","ssh-keygen","git"):
        executable(cmd)
    login(cfg)
    for sub,required in {
        "ssh":["--configure","--host-key","--authorized-key","--guest-listen","--proxy","--status","--enable"],
        "create":["--auto-stop","--auto-delete","--inbound","--disk-size","--memory","--cpus","--entrypoint"],
        "inspect":["--format"], "rm":["--force"]
    }.items():
        info=cli(cfg,sub,"--help",timeout=15)
        absent=[flag for flag in required if flag not in info]
        require(not absent, "Upgrade BoxLite CLI. Missing "+sub+" option(s) "+", ".join(absent))
    print(f"BoxLite for Orca {VERSION} · CLI flags and saved Cloud context OK. No VM created.")


def install(a):
    require(re.fullmatch(SAFE,a.context), "Use a simple context name, e.g. app.")
    require(not a.checkpoint or re.fullmatch(SAFE,a.checkpoint),"Invalid checkpoint ID or name.")
    require(not a.checkpoint or a.agents=="none","Use agents already installed in your checkpoint.")
    cfg={"version":VERSION,"context":a.context,"cli":executable("boxlite"),
         "agents":a.agents,"checkpoint":a.checkpoint,"idle":a.idle}
    check(cfg)
    write(ROOT/"bridge.py", Path(__file__).read_bytes())
    line='#!/bin/sh\nexec '+shlex.quote(sys.executable)+' -I -B "$HOME/.local/share/boxlite-orca/bridge.py" "$@"\n'
    write(ROOT/"run",line.encode())
    write(CONFIG,cfg)
    print("Helper installed. Open the folder containing orca-plugin.json in Orca → Plugins → Development folders.")
    print("Each new workspace is billable. No model credentials are copied.")


def git(repo,*args,**kw):
    return run(["git","--no-replace-objects","-C",repo,"-c","core.hooksPath=/dev/null",
                "-c","core.fsmonitor=false","-c","protocol.ext.allow=never",*args],
               "git "+args[0],**kw)


def repo_root(path):
    require(path and Path(path).is_absolute(),"A local repository path is required.")
    path = Path(path).resolve(strict=True)
    top=Path(os.fsdecode(git(path,"rev-parse","--show-toplevel").rstrip(b"\n"))).resolve()
    require(top==path,"Choose the root folder of a Git repository.")
    return top


def permission(repo):
    return folder(ROOT/"allow") / (hashlib.sha256(os.fsencode(repo)).hexdigest()+".json")


def repo_permission(a):
    repo=repo_root(str(Path(a.path).resolve()))
    file=permission(repo)
    if a.command=="allow-snapshot":
        write(file,{"repo":str(repo),"device":repo.stat().st_dev,"inode":repo.stat().st_ino})
        print("Future workspaces for this local folder will upload the selected committed tree to BoxLite Cloud.")
    else:
        file.unlink(missing_ok=True)
        print("Local commit upload disabled for this folder.")


def public_url(raw):
    match=re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                       r"([A-Za-z0-9-]{1,100})/([a-zA-Z0-9_.-]{1,150})/?",raw)
    if not match:
        return ""
    repo=match[2].removesuffix(".git")
    if not repo.strip("."):
        return ""
    return "https://github.com/"+match[1]+"/"+repo+".git"


def valid_branch(repo, value):
    require(value and len(value.encode())<=240 and not value.startswith("-")
            and value!="HEAD" and not value.startswith("refs/"),"Invalid workspace branch.")
    git(repo,"check-ref-format","refs/heads/"+value)
    return value


def plan():
    env=os.environ
    require(env.get("ORCA_RECIPE_RESULT_SCHEMA_VERSION")=="2",
            "This plugin requires Orca provisioned-root support (result version 2). Update Orca.")
    path=repo_root(env.get("ORCA_REPO_PATH"))
    branch=valid_branch(path,env.get("ORCA_REPO_BRANCH",""))
    ref=env.get("ORCA_REPO_REF","")
    head=env.get("ORCA_REPO_REF_HEAD","").lower()
    if not head and not ref:
        head=git(path,"rev-parse","--verify","HEAD^{commit}").decode().strip()
    require(re.fullmatch(SHA,head),"Orca must supply a pinned commit. Choose a committed base branch.")
    raw=env.get("ORCA_REPO_URL","")
    if not raw:
        try:
            raw=git(path,"config","--local","--get","remote.origin.url").decode().strip()
        except Error:
            raw=""
    url=public_url(raw)
    file=permission(path)
    local=False
    if file.exists():
        allowed=read(file)
        local=(allowed=={"repo":str(path),"device":path.stat().st_dev,"inode":path.stat().st_ino})
        require(local,"Local project was replaced. Reauthorize the folder before using it.")
    require(url or local, "Choose a public GitHub project or opt into local committed snapshots for this folder.")
    if ref.startswith("refs/remotes/origin/"):
        ref="refs/heads/"+ref[len("refs/remotes/origin/"):]
    elif ref.startswith("origin/"):
        ref="refs/heads/"+ref[7:]
    if not ref:
        ref=head
    if not re.fullmatch(SHA,ref):
        require(not ref.startswith("-") and len(ref.encode())<=300, "Invalid ref.")
        git(path,"check-ref-format",ref if ref.startswith("refs/") else "refs/heads/"+ref)
    return {"head":head,"branch":branch,"repo":str(path),"url":url,"ref":ref,"local":local}


def snapshot(p, tmp):
    # Build a one-commit shallow pack. No parent history, .git/config, working files or submodule repos.
    repo=p["repo"]
    sha=p["head"]
    require(git(repo,"cat-file","-t",sha).strip()==b"commit","Local base commit missing.")
    tree=git(repo,"rev-parse","--verify",sha+"^{tree}").strip().decode()
    ids=git(repo,"rev-list","--objects","--no-object-names",tree)
    require(ids and all(re.fullmatch(rb"[a-f0-9]{40}",line) for line in ids.splitlines()),"Invalid object list.")
    batch=sha.encode()+b"\n"+ids
    sizes=git(repo,"cat-file","--batch-check=%(objectsize)",data=batch)
    require(sum(int(n) for n in sizes.splitlines())<=MAX_PACK,
            "Snapshot exceeds the 80 MiB object limit. Use a smaller project.")
    with tmp.open("wb") as out:
        git(repo,"pack-objects","--stdout","--no-reuse-delta","--quiet",data=batch,stdout=out)
    require(0 < tmp.stat().st_size<=MAX_PACK,"Snapshot too large.")


def handle(instance):
    require(instance and len(instance)<=512,"Orca VM instance ID missing.")
    return hashlib.sha256(instance.encode()).hexdigest()[:32]


def loc(key):
    require(re.fullmatch(r"[0-9a-f]{32}",key),"Invalid local ID.")
    return STATE/key


@contextlib.contextmanager
def lock(key):
    f=folder(ROOT/"locks")/key
    fd=os.open(f,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise Error("Another operation on this workspace is active. Retry when it finishes.")
        yield
    finally:
        os.close(fd)


def record(key):
    d=loc(key)
    if not d.exists():
        return None
    folder(d)
    if not (d/"state.json").exists():
        return None
    s=read(d/"state.json")
    require(s["key"]==key and handle(s["instance"])==key and re.fullmatch(NAME,s["name"])
            and re.fullmatch(SAFE,s["context"]) and (not s["id"] or re.fullmatch(ID,s["id"])),
            "Local resource record invalid. Check the Cloud console.")
    return s


def save(s):
    write(folder(loc(s["key"]))/"state.json",s)


def inspect(cfg,s,*,allow_missing=False):
    data=cli(cfg,"inspect",s["id"] or s["name"],"-f","json",missing=allow_missing)
    if data is None:
        return None
    items=json.loads(data)
    require(isinstance(items,list) and len(items)==1,"Expected one BoxLite inspection result.")
    item=items[0]
    require(item["Name"]==s["name"] and re.fullmatch(ID,item["Id"])
            and (not s["id"] or item["Id"]==s["id"]),
            "BoxLite ID or name changed. Refusing to operate on a different box.")
    # Recover an interrupted create only by a private, randomly generated name.
    if not s["id"]:
        s["id"]=item["Id"]
        save(s)
    return str((item.get("State") or {}).get("Status") or item["Status"]).lower()


def start(cfg,s,state):
    if state=="running":
        return
    if state not in ("starting","booting"):
        cli(cfg,"start",s["id"],timeout=300)
    for _ in range(30):
        if inspect(cfg,s)=="running":
            return
        time.sleep(1)
    raise Error("VM did not become ready. Check the console.")


def host(s):
    return s["name"]+".boxlite.invalid"


def target(s):
    key=s["key"]
    path=loc(key)
    runner=str(ROOT/"run")
    require(not any(c in runner for c in "\n\r%\x00"),"Unsupported home path.")
    return {"label":"BoxLite · "+s["name"],"host":host(s),"port":22,"username":"box",
            "identityFile":str(private(path/"client")),"identitiesOnly":True,
            "proxyCommand":"/bin/sh "+shlex.quote(runner)+" proxy "+key}


def proxy(key):
    s=record(key)
    require(s and s["id"] and s["phase"] in ("preparing","ready"),"Workspace unavailable.")
    cfg=settings()
    # No tokens in the command string. The CLI uses its stored login.
    os.chdir(ROOT)
    os.execve(cfg["cli"],[cfg["cli"],"--context",s["context"],"ssh","--proxy",s["id"]],ENV)


def seed_keys(s):
    d=loc(s["key"])
    for k in ("client","host"):
        run([executable("ssh-keygen"),"-q","-t","ed25519","-C","boxlite-orca","-N","","-f",d/k],
            "local SSH key generation")
    pub=(d/"host.pub").read_text().split()[:2]
    require(len(pub)==2 and pub[0]=="ssh-ed25519","Missing SSH host public key.")
    write(d/"known_hosts",(" ".join([host(s),*pub])+"\n").encode())


def setup_ssh(cfg,s,first):
    d=loc(s["key"])
    def configure():
        return json.loads(cli(cfg,"ssh","--configure",s["id"],"--host-key",str(private(d/"host")),
                     "--login","box","--authorized-key",str(d/"client.pub"),
                     "--guest-listen","0.0.0.0:22"))
    if first:
        info=configure()
    else:
        info=json.loads(cli(cfg,"ssh","--status",s["id"]))
        if not info.get("enabled"):
            if info.get("generation")==0:
                info=configure()
            else:
                info=json.loads(cli(cfg,"ssh","--enable",s["id"]))
    require(info.get("enabled"),"Guest SSH did not start.")
    pub=info.get("host_public_key")
    if pub:
        require(pub.split()[:2]==(d/"host.pub").read_text().split()[:2],
                "Guest SSH host key changed. Verify the box before reconnecting.")
    fp=text([executable("ssh-keygen"),"-lf",d/"host.pub"],"SSH fingerprint").split()[1]
    log("Verify this host fingerprint in Orca:",fp)


def ssh(s,command,label,*,data=None,timeout=150):
    t=target(s)
    kh=private(loc(s["key"])/"known_hosts")
    require('"' not in str(kh) and '\\' not in str(kh),"Unsupported home path.")
    return run([executable("ssh"),"-F","/dev/null","-T","-i",t["identityFile"],
        "-o","BatchMode=yes","-o","IdentitiesOnly=yes","-o","IdentityAgent=none",
        "-o","StrictHostKeyChecking=yes","-o",'UserKnownHostsFile="'+str(kh)+'"',
        "-o","GlobalKnownHostsFile=/dev/null","-o","ConnectTimeout=35",
        "-o","ProxyCommand="+t["proxyCommand"],"-p","22","box@"+t["host"],command],
        label,timeout=timeout,data=data)


def initialize(s,p,pack,cfg):
    log("Checking SSH and preparing the selected commit…")
    root=shlex.quote(PROJECT)
    ssh(s,f"set -eu; command -v git >/dev/null; test ! -e {root}; mkdir -p {root}; "
          f"git -C {root} init -q","SSH handshake or workspace setup")
    packages={"codex":"@openai/codex","claude":"@anthropic-ai/claude-code",
              "both":"@openai/codex @anthropic-ai/claude-code"}
    if cfg["agents"] in packages:
        log("Installing selected agent CLIs inside the box…")
        ssh(s,"cd / && npm install -g --no-audit --no-fund "+packages[cfg["agents"]],
            "Install agent CLIs",timeout=450)
    prefix="set -eu; export GIT_TERMINAL_PROMPT=0; cd "+root+"; "
    head=p["head"]
    branch=shlex.quote(p["branch"])
    init=prefix
    if p["url"]:
        init+="git remote add origin "+shlex.quote(p["url"])+"; "
    if p["local"]:
        cmd=init+"git index-pack --stdin >/dev/null; printf '%s\\n' "+head+" > .git/shallow"
        ssh(s,cmd,"Transfer selected Git commit",data=pack.read_bytes(),timeout=360)
    else:
        ref=shlex.quote(p["ref"])
        # Preserve Orca's pin even if the remote ref advances during provisioning.
        cmd=init+"git fetch --quiet --no-tags --depth=50 origin "+ref+" || git fetch --quiet --no-tags --depth=1 origin "+head
        cmd+="; git cat-file -e "+head+"^{commit} || git fetch --quiet --no-tags --depth=1 origin "+head
        ssh(s,cmd,"Fetch public GitHub commit (private repos require allow-snapshot)",timeout=360)
    cmd=prefix+"git -c advice.detachedHead=false checkout --quiet -b "+branch+" "+head
    cmd+="; test \"$(git rev-parse HEAD)\" = "+head+"; test \"$(git symbolic-ref --short HEAD)\" = "+branch
    ssh(s,cmd,"Verify workspace branch and commit")


def result(s):
    return {"schemaVersion":2,"checkoutMode":"provisioned-root",
            "connection":{"type":"ssh","target":target(s),"projectRoot":PROJECT},
            "userData":{"provider":"boxlite-cloud","resourceId":s["id"],"localId":s["key"]}}


def destroy(cfg,s):
    old=s["phase"]
    state=inspect(cfg,s,allow_missing=True)
    if state is None and old!="deleting":
        raise Error("The box cannot be confirmed in this context. Check "+s["name"]+
                    " in the Cloud console. Kept the local record for recovery.")
    if state is not None:
        s["phase"]="deleting"
        save(s)
        cli(cfg,"rm","-f",s["id"],timeout=180)
    # Only private, plugin-created data in this instance directory is removed.
    shutil.rmtree(loc(s["key"]))
    log("Removed",s["name"])


def create(cfg,key,instance,project,recipe):
    p=plan()
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        pack=Path(temp)/"commit.pack"
        if p["local"]:
            snapshot(p,pack)
        s={"key":key,"instance":instance,"project":project,"recipe":recipe,"name":"orca-"+secrets.token_hex(10),
           "context":cfg["context"],"phase":"requesting","id":"","head":p["head"],"branch":p["branch"],
           "repoKey":hashlib.sha256(os.fsencode(p["repo"])).hexdigest()}
        save(s)
        log("Creating a billable BoxLite Cloud VM:",s["name"])
        args=["create","--name",s["name"]]
        if cfg["checkpoint"]:
            args+=["--checkpoint",cfg["checkpoint"]]
        else:
            args+=["--cpus","1","--memory","2048","--disk-size","10","--inbound","enabled",
                   "--auto-stop",str(cfg["idle"])+"m","--auto-delete","0",
                   "--entrypoint","sleep","node:22-bookworm","--","infinity"]
        try:
            ident=cli(cfg,*args,timeout=360)
            require(re.fullmatch(ID,ident),"Unrecognized create response.")
        except BaseException:
            log("Creation unconfirmed. Check the console for",s["name"],
                "before retrying. Local recovery ID:",key)
            raise
        s.update(id=ident,phase="preparing")
        save(s)
        try:
            state=inspect(cfg,s)
            start(cfg,s,state)
            seed_keys(s)
            setup_ssh(cfg,s,True)
            initialize(s,p,pack,cfg)
            obj=result(s)
            s["phase"]="ready"
            save(s)
            log("Ready:",s["name"])
            return obj
        except BaseException:
            log("Setup failed. Cleaning up the new VM…")
            try:
                destroy(cfg,s)
            except BaseException:
                log("Cleanup incomplete. Check",s["name"],"in the console. Local recovery ID:",key)
            raise


def request(mode):
    env=os.environ
    require(env.get("ORCA_VM_MODE",mode)==mode,"Recipe mode mismatch.")
    instance=env.get("ORCA_VM_INSTANCE_ID","")
    payload={}
    if mode!="create":
        body=sys.stdin.buffer.read(1048577)
        require(0<len(body)<=1048576,"Invalid lifecycle payload size.")
        payload=json.loads(body)
        require(isinstance(payload,dict) and payload.get("schemaVersion")==1 and payload.get("mode")==mode,
                "Invalid Orca lifecycle operation.")
        other=payload.get("instanceId","")
        require(not instance or not other or other==instance,"Orca instance mismatch.")
        instance=instance or other
    key=handle(instance)
    recipe=env.get("ORCA_RECIPE_ID") or payload.get("recipeId","")
    project=env.get("ORCA_PROJECT_ID") or payload.get("projectId","")
    require(recipe and payload.get("recipeId",recipe)==recipe and payload.get("projectId",project)==project,
            "Orca project or recipe mismatch.")
    with lock(key):
        cfg=settings()
        s=record(key)
        if not s:
            if mode=="destroy":
                log("No owned local entry. Nothing deleted. Check the Cloud console if local records were lost.")
                return
            require(mode=="create","Local VM record not found. Check the BoxLite console.")
            login(cfg)
            return create(cfg,key,instance,project,recipe)
        require(s["instance"]==instance and s["recipe"]==recipe and
                (not project or not s["project"] or s["project"]==project),"Resource ownership mismatch.")
        existing=payload.get("recipeResult")
        if existing:
            meta=existing.get("userData",{})
            require(meta.get("provider")=="boxlite-cloud" and meta.get("resourceId")==s["id"]
                    and meta.get("localId")==key,"Refusing a mismatched resource ID.")
        cfg["context"]=s["context"]
        login(cfg)
        if mode=="destroy":
            return destroy(cfg,s)
        require(s["phase"] in ("ready","stopped"),"Partial setup found. Remove this instance before retrying.")
        if mode=="create":
            p=plan()
            require(p["head"]==s["head"] and p["branch"]==s["branch"]
                    and hashlib.sha256(os.fsencode(p["repo"])).hexdigest()==s["repoKey"],
                    "The VM ID already belongs to another checkout.")
        state=inspect(cfg,s)
        if mode=="suspend":
            if state!="stopped":
                cli(cfg,"stop",s["id"],timeout=180)
            s["phase"]="stopped"
            save(s)
            log("Stopped. Disk is retained and billed. Processes will restart on wake.")
            return
        start(cfg,s,state)
        setup_ssh(cfg,s,False)
        s["phase"]="ready"
        save(s)
        ssh(s,"git -C "+shlex.quote(PROJECT)+" rev-parse --is-inside-work-tree","Reconnect to saved repository")
        return result(s)


def listing():
    print("Local ID                          Last operation   Cloud name                  Context")
    for entry in sorted(STATE.iterdir()):
        if re.fullmatch(r"[a-f0-9]{32}",entry.name):
            s=record(entry.name)
            if s:
                print(f"{s['key']:<34}{s['phase']:<17}{s['name']:<28}{s['context']}")
    print("Local records only. Check Cloud for actual usage and billing.")


def tool(a):
    key=a.local_id
    loc(key)
    with lock(key):
        s=record(key)
        require(s,"Unknown local ID.")
        if a.command=="forget":
            require(a.confirm==s["name"],"Supply the matching Cloud name with --confirm.")
            shutil.rmtree(loc(key))
            print("Removed local metadata and keys only. Cloud resources were not changed.")
            return
        cfg=settings()
        cfg["context"]=s["context"]
        login(cfg)
        if a.command=="remove":
            require(a.confirm==s["name"],"Supply the matching Cloud name with --confirm.")
            destroy(cfg,s)
            return
        require(s["phase"]=="ready" and inspect(cfg,s)=="running","Start the workspace in Orca first.")
        require(1024<=a.port<=65535,"Choose a web port between 1024 and 65535.")
        if a.command=="revoke":
            cli(cfg,"network","tunnel","--revoke",s["id"],str(a.port))
            print("Tunnel revoked.")
        else:
            require(a.public,"Preview links are public. Review the content, then use --public.")
            url=cli(cfg,"network","tunnel",s["id"],str(a.port))
            require(re.fullmatch(r"https://[a-zA-Z0-9.-]+\.boxlite\.ai/?",url),
                    "Unexpected tunnel URL. Check the console or revoke this port before sharing.")
            print(url)


def main():
    os.umask(0o077)
    folder(ROOT)
    folder(STATE)
    parser=argparse.ArgumentParser(description="BoxLite for Orca · local helper")
    sub=parser.add_subparsers(dest="command",required=True)
    inst=sub.add_parser("install",help="Check prerequisites and install the per-user helper without starting a VM")
    inst.add_argument("--context",default="app")
    inst.add_argument("--agents",choices=("none","claude","codex","both"),default="none")
    inst.add_argument("--idle",type=int,choices=(15,30,60,120,240),default=60,help="Idle stop after N minutes")
    inst.add_argument("--checkpoint",default="",help="Start from this prepared cloud checkpoint, inheriting its settings")
    sub.add_parser("doctor",help="Check saved login and tools. No VM created")
    sub.add_parser("list",help="Show local ownership records")
    for cmd in ("allow-snapshot","deny-snapshot"):
        sub.add_parser(cmd).add_argument("path")
    for cmd in ("preview","revoke","remove","forget","proxy"):
        add=sub.add_parser(cmd)
        add.add_argument("local_id")
        if cmd in ("preview","revoke"):
            add.add_argument("port",type=int)
        if cmd=="preview":
            add.add_argument("--public",action="store_true")
        if cmd in ("remove","forget"):
            add.add_argument("--confirm",required=True,help="Exact Cloud box name from list")
    for cmd in MODES:
        sub.add_parser(cmd,help="Run by Orca")
    a=parser.parse_args()
    if a.command=="install":
        install(a)
    elif a.command=="doctor":
        check(settings())
        for name in ("bridge.py","run"):
            private(ROOT/name)
        require((ROOT/"bridge.py").read_bytes()==Path(__file__).read_bytes(),
                "Helper was updated. Re-run install from the desired release.")
    elif a.command=="list":
        listing()
    elif a.command in ("allow-snapshot","deny-snapshot"):
        repo_permission(a)
    elif a.command=="proxy":
        proxy(a.local_id)
    elif a.command in MODES:
        value=request(a.command)
        if value:
            print(json.dumps(value,ensure_ascii=True,separators=(",",":")),flush=True)
    else:
        tool(a)


if __name__=="__main__":
    def cancel(sig,frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
    try:
        main()
    except KeyboardInterrupt:
        log("Interrupted. Verify any pending VM in the Cloud console.")
        sys.exit(130)
    except Error as exc:
        log(str(exc))
        sys.exit(1)
    except (ValueError,TypeError,KeyError,AttributeError,UnicodeError,IndexError):
        log("Unexpected input or response. Check Orca and BoxLite versions and local records.")
        sys.exit(1)
    except OSError as exc:
        log("Local operation failed:",exc.strerror or type(exc).__name__)
        sys.exit(1)
