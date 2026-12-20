"""Offline unit tests. No credentials, network or Cloud resources needed."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
import boxlite_orca as b


class Plugin(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.state=self.root/"instances"
        self.state.mkdir(mode=0o700)
        mock=patch.multiple(b,ROOT=self.root,STATE=self.state,CONFIG=self.root/"settings.json")
        mock.start()
        self.addCleanup(mock.stop)

    def test_plugin(self):
        manifest=json.loads((BASE/"orca-plugin.json").read_text())
        self.assertEqual(manifest["manifestVersion"],2)
        self.assertEqual(manifest["execution"],"declarative")
        self.assertEqual(manifest["version"],b.VERSION)
        recipe=json.loads((BASE/manifest["contributes"]["vmRecipes"][0]["path"]).read_text())
        self.assertEqual(recipe["checkoutMode"],"provisioned-root")
        for mode in b.MODES:
            self.assertEqual(recipe[mode],'/bin/sh "$HOME/.local/share/boxlite-orca/run" '+mode)

    def test_sanitize(self):
        for bad in ["https://user:secret@github.com/t/p","https://github.com.evil.example/a/b",
                    "https://github.com/owner/..","git@github.com:ab/project#token","file:///private",
                    "https://github.com/o/pr?token=1","https://github.com/o/-bad.git;echo"]:
            self.assertEqual(b.public_url(bad),"")
        self.assertEqual(b.public_url("git@github.com:owner/proj.git"),"https://github.com/owner/proj.git")
        self.assertNotIn("BOXLITE_API_KEY",b.ENV)

    def test_credentials_out_of_results(self):
        key=b.handle("demo")
        d=b.folder(b.loc(key))
        b.write(d/"client",b"sensitive-fixture")
        result=b.result({"key":key,"id":"vmid123","name":"orca-"+"a"*20})
        self.assertEqual(result["schemaVersion"],2)
        self.assertEqual(result["connection"]["type"],"ssh")
        self.assertNotIn("sensitive-fixture",json.dumps(result))
        self.assertEqual(result["userData"]["localId"],key)

    def test_ownership(self):
        with patch.object(b,"cli",return_value='[{"Id":"otherbox","Name":"wrong"}]') as call:
            with self.assertRaises(b.Error):
                b.destroy({},{"id":"ourbox","name":"ours","phase":"ready"})
            self.assertEqual(call.call_count,1)
            self.assertEqual(call.call_args.args[1],"inspect")

    def test_one_transaction(self):
        key=b.handle("one")
        with b.lock(key):
            with self.assertRaises(b.Error):
                with b.lock(key):
                    self.fail("acquired a duplicate lock")
        with self.assertRaises(b.Error):
            b.loc('../../not-a-key')

    def test_exact_commit_pack(self):
        repo=self.root/"project with spaces"
        repo.mkdir()
        def git(*args):
            return subprocess.check_output(["git","-C",str(repo),"-c","user.name=Demo",
                "-c","user.email=test@example.invalid","-c","core.hooksPath=/dev/null",*args],env=b.ENV)
        git("init","--quiet")
        for n in (1,2):
            (repo/"file").write_text(str(n))
            git("add","file")
            git("commit","--quiet","-m","test")
        (repo/"file").write_text("changed")
        (repo/".env").write_text("never copy")
        entry={"head":git("rev-parse","HEAD").decode().strip(),"repo":str(repo)}
        pack=self.root/"test.pack"
        b.snapshot(entry,pack)
        dest=self.root/"dest"
        dest.mkdir()
        b.git(dest,"init","--quiet")
        b.git(dest,"index-pack","--stdin",data=pack.read_bytes())
        (dest/".git/shallow").write_text(entry["head"]+"\n")
        b.git(dest,"checkout","--quiet","-b","topic",entry["head"])
        self.assertFalse((dest/".env").exists())
        self.assertEqual((dest/"file").read_text(),"2")
        self.assertEqual(b.git(dest,"rev-list","--count","HEAD").strip(),b"1")

    def test_invalid_input(self):
        with self.assertRaises(b.Error):
            b.handle("")
        with self.assertRaises(b.Error):
            b.valid_branch(self.root,"--help")
        with self.assertRaises(b.Error):
            b.valid_branch(self.root,"a..b")

    def test_result_id_mismatch(self):
        class Data:
            buffer=__import__("io").BytesIO(b'{"mode":"destroy","instanceId":"another","schemaVersion":1}')
        with patch.dict(os.environ,{"ORCA_VM_MODE":"destroy","ORCA_VM_INSTANCE_ID":"owner"}),patch.object(sys,"stdin",Data):
            with self.assertRaisesRegex(b.Error,"mismatch"):
                b.request("destroy")
