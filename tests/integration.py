"""External integration harness: isolated HOME, stdio-only local OpenSSH, real Git, emulated BoxLite API."""
from pathlib import Path
import os, subprocess as sp, json, tempfile, sys, shlex, getpass, time
if not __debug__ or not Path("/usr/sbin/sshd").is_file() or os.getuid()==0:
    sys.exit("Use a non-root Linux host with /usr/sbin/sshd and Python assertions enabled.")
base=Path(__file__).resolve().parents[1]
tmp=tempfile.TemporaryDirectory(prefix="boxlite-e2e-")
home=Path(tmp.name);bin=home/'bin';bin.mkdir()
repo=home/'demo repo';repo.mkdir()
def script(path,code):
    path.write_text('#!'+sys.executable+'\n'+code)
    path.chmod(0o700)
script(bin/'ssh','''
import sys,os,getpass
args=[a.replace("box@orca-",getpass.getuser()+"@orca-") if a.startswith("box@orca-") else a for a in sys.argv[1:]]
os.execv("/usr/bin/ssh",["ssh",*args])
''')
script(home/'loop',f'''
from pathlib import Path
import os,sys,subprocess,shlex
home=Path({str(home)!r})
box=home/sys.argv[1]
root=box/"workspace"/"orca"
cmd=os.environ["SSH_ORIGINAL_COMMAND"].replace("/workspace/orca",str(root))
with (home/"actions").open("a") as f:print(cmd,file=f)
if "git fetch " in cmd:
    # Fetch only from the signed-off local test fixture, never from the internet.
    cmd=cmd.replace("https://github.com/demo/repo.git",shlex.quote({str(repo)!r}))
if (home/"failcheckout").exists() and "checkout --quiet" in cmd:
    sys.exit(17)
os.chdir(box)
os.environ.update(HOME=str(home),GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL="/dev/null")
os.execv("/bin/sh",["sh","-c",cmd])
''')
script(bin/'boxlite',r'''
import os,sys,subprocess,json,shutil,secrets,getpass
from pathlib import Path
d=Path.home()
args=sys.argv[1:]
local=args[0]=='--home'
with (d/'invocations').open("a") as f:print(json.dumps(args),file=f)
if local:
    assert args[:4]==['--home',str(d/'.local/share/boxlite-orca-v3/runtime'),'--context','embedded']
    a=args[4:]
    assert '--auto-stop' not in a and '--auto-delete' not in a and '--checkpoint' not in a
    assert a[0] not in ['auth','network']
else:
    assert args[:2]==['--context','app']
    a=args[2:]
    assert (d/'cloud-login').is_file(), 'Cloud accessed before opt-in'
assert not any(k in os.environ for k in ('BOXLITE_CONTEXT','BOXLITE_REST_URL','BOXLITE_HOME'))
assert "BOXLITE_API_KEY" not in os.environ
with (d/'log').open('a') as f: print(json.dumps(a),file=f)
if a==["context","ls"]:
    assert local
    print("NAME                     ENDPOINT")
    print("default                  embedded")
    print("embedded *               embedded")
elif a[0]=="auth":
    print("Logged in to:    https://api.boxlite.ai")
elif "--help" in a:
    print("--configure --host-key --authorized-key --guest-listen --proxy --status --enable --auto-stop --auto-delete --inbound --disk-size --memory --cpus --entrypoint --format --force")
elif a[0]=="create":
    identifier="box"+secrets.token_hex(6)
    box=d/identifier
    box.mkdir()
    (box/"backend").write_text("embedded" if local else "app")
    if not local: assert '--auto-stop' in a
    (box/"name").write_text(a[2]);(box/"status").write_text("configured")
    if (d/"timeout").exists():sys.exit(123)
    print(identifier)
elif a[0]=="inspect":
    names=[p for p in d.glob('box*') if (p/'name').exists() and (p.name==a[1] or (p/'name').read_text()==a[1])]
    if not names:
        print("no such box: "+a[1],file=sys.stderr);sys.exit(1)
    box=names[0]
    print(json.dumps([dict(Id=box.name,Name=(box/'name').read_text(),State=dict(Status=(box/'status').read_text()))]))
elif a[0] in ['start','stop']:
    (d/a[1]/"status").write_text("running" if a[0]=='start' else "stopped")
elif a[0]=="rm":
    assert a[1]=="-f" and a[2].startswith("box") and (d/a[2]/"status").is_file()
    shutil.rmtree(d/a[2])
elif a[0]=="ssh":
    box=d/a[2]
    assert (box/'backend').read_text()==('embedded' if local else 'app')
    assert (box/"status").read_text()=="running"
    if a[1]=="--configure":
        priv=Path(a[a.index("--host-key")+1]);pub=Path(a[a.index('--authorized-key')+1])
        config=box/"conf"
        config.write_text(f"HostKey {priv}\nAuthorizedKeysFile {pub}\nPasswordAuthentication no\nKbdInteractiveAuthentication no\nAuthenticationMethods publickey\nPermitRootLogin no\nAllowUsers {getpass.getuser()}\nAllowTcpForwarding no\nAllowAgentForwarding no\nPermitTunnel no\nForceCommand {d}/loop {box.name}\n")
        (box/"pub").write_text(Path(str(priv)+".pub").read_text())
    if a[1]=="--proxy":
        os.execv("/usr/sbin/sshd",["sshd","-i","-e","-f",str(box/'conf')])
    print(json.dumps({"enabled":True,"host_public_key":(box/'pub').read_text()}))
elif a[0]=="network":
    if "--revoke" not in a:print("https://example.proxy.boxlite.ai")
else:sys.exit(5)
''')
env={**os.environ,"HOME":str(home),"PATH":str(bin)+":"+os.environ["PATH"],"BOXLITE_API_KEY":"never-echo-fixture-secret","BOXLITE_CONTEXT":"app","BOXLITE_REST_URL":"https://example.invalid","BOXLITE_HOME":"/ignored","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null"}
def call(*args,check=True,stdin=None,extra=None):
    res=sp.run(args,capture_output=True,cwd=repo,env={**env,**(extra or {})},input=stdin,timeout=20)
    assert b'never-echo-fixture-secret' not in res.stdout+res.stderr
    if check and res.returncode!=0:
        print("FAILED:",args,res.stderr.decode(),res.stdout.decode())
        print((home/'actions').read_text() if (home/'actions').exists() else 'no actions')
        print((home/'log').read_text());raise RuntimeError("failure")
    if not check:
        assert res.returncode!=0
        return res.stderr.decode()
    return res.stdout.decode().strip()
def git(*args):return call("git",*args)
git("init","-q","-b","main")
git("config","user.name","Test")
git("config","user.email","demo@example.invalid")
for n in range(2):
    (repo/'file').write_text(str(n))
    git('add','file')
    git('commit','-q','-m','test')
head=git("rev-parse","HEAD")
(repo/'file').write_text("secret_uncommitted")
(repo/'.env').write_text("never_upload")
def helper(*args,**kw):return call(sys.executable,'-I',str(base/'boxlite_orca.py'),*args,**kw)
print(helper('install'))
print(helper('doctor'))

def lifecycle(mode,instance="caseA",meta=None,check=True,override=None,backend="cloud"):
    recipe=json.loads((base/"recipes"/(backend+".json")).read_text())
    envs=dict(ORCA_RECIPE_ID="boxlite-"+backend,ORCA_RECIPE_RESULT_SCHEMA_VERSION="2",ORCA_VM_INSTANCE_ID=instance,ORCA_PROJECT_ID="p1",ORCA_VM_MODE=mode,ORCA_REPO_URL="https://github.com/demo/repo.git",ORCA_REPO_PATH=str(repo),ORCA_REPO_REF_HEAD=head,ORCA_REPO_REF="main",ORCA_REPO_BRANCH="test/feature-1")
    envs.update(override or {})
    payload=dict(instanceId=instance,projectId="p1",recipeId="boxlite-"+backend,mode=mode,schemaVersion=1)
    if meta:payload.update(recipeResult=meta)
    result=call("/bin/sh","-c",recipe[mode],extra=envs,check=check,stdin=json.dumps(payload).encode() if mode!="create" else b"")
    if mode in ("create","resume") and check:return json.loads(result)
    return result
def assert_root(result):
    d=home/result['userData']['resourceId']/'workspace'/'orca'
    assert (d/'file').read_text()=='1' and not (d/'.env').exists()
    assert git('-C',str(d),'rev-parse','HEAD')==head
    assert git('-C',str(d),'branch','--show-current')=='test/feature-1'
    assert result['checkoutMode']=="provisioned-root" and result['schemaVersion']==2
    assert 'PRIVATE KEY' not in json.dumps(result)
    return d
def local(mode,**kw):return lifecycle(mode,instance="local1",backend="local",**kw)
def cloud_calls():
    return [json.loads(l) for l in (home/'invocations').read_text().splitlines() if json.loads(l)[0]!="--home"]

assert "Direct Cloud is off" in lifecycle("create",check=False)
loc=local("create")
assert loc["userData"]["provider"]=="boxlite-local"
guest=assert_root(loc)
assert local("create")==loc
local("suspend",meta=loc)
assert local("resume",meta=loc)==loc
key=loc["userData"]["localId"]
assert 'Cloud-only' in helper('preview',key,'3000','--public',check=False)
assert 'ownership mismatch' in lifecycle('destroy',instance="local1",meta=loc,check=False)
assert guest.is_dir() and not cloud_calls()
print("PASS local install, start, stop, resume, no Cloud login, no remote fallback")
def guest_git(*args):return git("-C",str(guest),"-c","user.name=Local","-c","user.email=local@example.invalid",*args)
(guest/"from-VM").write_text("local result")
assert "outstanding changes" in helper("handoff",key,check=False)
guest_git("add","from-VM")
guest_git("commit","-qm","first VM edit")
(guest/"from-VM").write_text("final result")
guest_git("commit","-qam","second VM edit")
vm_head=guest_git("rev-parse","HEAD")
def prepare():
    info=helper("handoff")
    return next(l.split()[1] for l in info.splitlines() if l.startswith("Branch:"))
branch=prepare()
assert git("rev-parse",branch)==vm_head
assert git("rev-parse","HEAD")==head and git("branch","--show-current")=="main"
assert not (repo/"from-VM").exists() and (repo/"file").read_text()=="secret_uncommitted"
assert "accept-billing" in helper("approve",branch,vm_head,check=False)
assert "Wrong handoff" in helper("approve",branch,head,"--accept-billing",check=False)
assert not cloud_calls()
print("PASS clean committed guest changes exported with exact commit, without upload, host edits unchanged")
(home/'cloud-login').touch()
choice={"ORCA_REPO_REF_HEAD":vm_head,"ORCA_REPO_REF":branch,"ORCA_REPO_BRANCH":"cloud/test"}
assert 'approve' in lifecycle('create',override=choice,check=False)
helper("approve",branch,vm_head,"--accept-billing")
assert not [a for a in cloud_calls() if a[2:4]==["create","--name"]]
assert 'mismatch' in lifecycle("create",override={**choice,"ORCA_REPO_REF_HEAD":head},check=False)
accepted=lifecycle("create",override=choice)
assert accepted["userData"]["provider"]=="boxlite-cloud"
cloud=home/accepted["userData"]["resourceId"]/"workspace"/"orca"
assert git("-C",str(cloud),"rev-parse","HEAD")==vm_head
assert git("-C",str(cloud),"rev-list","--count","HEAD")=="1"
assert git("-C",str(cloud),"branch","--show-current")=="cloud/test"
assert (cloud/"from-VM").read_text()=="final result"
assert not (cloud/".env").exists() and (cloud/"file").read_text()=="1"
assert 'already used' in lifecycle('create','replay',override=choice,check=False)
assert lifecycle('create',override=choice)==accepted
assert len([a for a in cloud_calls() if a[2:4]==["create","--name"]])==1
lifecycle("destroy",meta=accepted)
assert guest.is_dir() and (guest/"from-VM").read_text()=="final result"
branch=prepare()
helper("approve",branch,vm_head,"--accept-billing")
helper("cancel",branch)
assert 'canceled' in lifecycle('create','canceled',override={**choice,'ORCA_REPO_REF':branch},check=False)
assert git("rev-parse",branch)==vm_head
local("destroy",meta=loc)
assert not guest.exists()
print("PASS one-time approval, correct commit, no history or untracked files, cancellation, no duplicate billing, separate teardown")
print(helper("install","--enable-cloud"))
assert "pinned" in lifecycle("create",override={"ORCA_REPO_REF_HEAD":"-h"},check=False)
assert "public GitHub" in lifecycle("create",override={"ORCA_REPO_URL":"https://user:private@github.com/example/a.git"},check=False)
assert not list(home.glob('box*'))
first=lifecycle('create')
d=assert_root(first)
assert lifecycle('create')==first
(d/"draft").write_text("unsaved draft")
print('PASS public fetch, exact pinned branch, SSH host verification, idempotent create')
print(helper('allow-snapshot',str(repo)))
second=lifecycle('create','caseB')
d2=assert_root(second)
assert (d2/'.git/shallow').exists()
assert git('-C',str(d2),'rev-list','--count','HEAD')=="1"
assert d2!=d and len(list(home.glob("box*")))==2
print("PASS two concurrent isolated workspaces, single commit, no uncommitted files, no local token")
assert "mismatch" in lifecycle('destroy',meta=second,check=False)
lifecycle("suspend",meta=first);lifecycle("suspend",meta=first)
assert lifecycle("resume",meta=first)==first and (d/"draft").read_text()=="unsaved draft"
local_id=first['userData']['localId']
assert 'public' in helper("preview",local_id,"3000",check=False)
assert helper("preview",local_id,"3000","--public")=="https://example.proxy.boxlite.ai"
helper("revoke",local_id,"3000")
print("PASS cross-box deletion blocked, stop, resume with draft, explicit URL opt-in and revoke")
lifecycle('destroy',meta=first);lifecycle('destroy',meta=first)
assert d2.is_dir() and not d.exists()
lifecycle('destroy','caseB',meta=second)
(home/'failcheckout').touch()
assert 'cleaning up' in lifecycle('create','caseC',check=False).lower()
assert not list(home.glob('box*'))
(home/'failcheckout').unlink()
(home/"timeout").touch()
assert 'unconfirmed' in lifecycle('create','caseD',check=False)
assert len(list(home.glob('box*')))==1
lifecycle('destroy','caseD')
assert not list(home.glob('box*'))
print('PASS exact teardown, retry, failed clone rollback, interrupted-start recovery, no orphan test VMs')
