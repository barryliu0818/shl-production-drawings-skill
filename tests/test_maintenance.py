"""仅用临时目录、虚构包和内存中的 GitHub 响应，不发网络请求。"""
import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import io
import json
import sys
import unittest
import zipfile
import ezdxf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import skill_update as u
import skill_feedback as f

V1 = "1"*40
V2 = "2"*40


class LocalCase(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"skills"/"demo"
        self.state = Path(tmp.name)/"state"
        self.root.mkdir(parents=True)
        self.state.mkdir()
        # No real CLI or HTTP operations, even if test behavior changes.
        for obj, attr in [(u,"urlopen"),(f.subprocess,"run")]:
            blocker = patch.object(obj,attr,side_effect=AssertionError("unexpected external request"))
            blocker.start()
            self.addCleanup(blocker.stop)


class Update(LocalCase):
    def setUp(self):
        super().setUp()
        self.before = {
            "SKILL.md":b"---\nname: shl-production-drawings\n---\n",
            "scripts/skill_update.py":b"# stub",
            "scripts/skill_feedback.py":b"# stub",
            "references/maintenance.md":b"v1",
            "references/old.md":b"old"
        }
        self.after = {**self.before, "references/maintenance.md":b"v2",
                      "tests/new.py":b"pass\n"}
        del self.after["references/old.md"]
        for key,data in self.before.items():
            u.write(self.root/key,data)
        self.call("check",version=V1,data=self.before)

    def call(self, action, confirm=None, version=V2, data=None):
        args = argparse.Namespace(action=action,confirm=confirm,layout=None,base=None)
        with patch.object(u,"download",return_value=(version,data or self.after)):
            return u.run(args,self.root,self.state)

    def test_auto_applies_one_snapshot_and_keeps_local_files(self):
        local = self.root/"references/local.md"
        local.write_bytes(b"custom")
        args=argparse.Namespace(action="auto",confirm=None,layout=None,base=None)
        with patch.object(u,"download",return_value=(V2,self.after)) as fetch:
            result=u.run(args,self.root,self.state)
            fetch.assert_called_once_with()
        self.assertIn("backup",result)
        self.assertEqual((self.root/"references/maintenance.md").read_bytes(),b"v2")
        self.assertTrue((self.state/result["backup"]/"complete").exists())
        self.assertEqual(local.read_bytes(),b"custom")
        self.assertNotIn("backup",self.call("auto"))

    def test_auto_conflict_is_all_or_nothing(self):
        custom=self.root/"references/maintenance.md"
        custom.write_bytes(b"site")
        result=self.call("auto")
        self.assertIn("references/maintenance.md", result["conflicts"])
        self.assertEqual(custom.read_bytes(),b"site")
        self.assertTrue((self.root/"references/old.md").exists())
        self.assertFalse((self.root/"tests/new.py").exists())
        self.assertEqual(json.loads((self.state/"installed.json").read_bytes())["version"],V1)

    def test_auto_respects_rollback_until_next_version(self):
        receipt=self.call("auto")
        self.call("rollback",receipt["backup"])
        self.assertNotIn("backup",self.call("auto"))
        self.assertEqual((self.root/"references/maintenance.md").read_bytes(),b"v1")
        self.assertIn("backup",self.call("auto",version="3"*40))

    def test_auto_refuses_unknown_install(self):
        (self.state/"installed.json").unlink()
        self.assertIn("differences",self.call("auto"))
        self.assertEqual((self.root/"references/maintenance.md").read_bytes(),b"v1")

    def test_auto_restores_after_write_failure(self):
        write=u.write
        def fail(path, data):
            if path==self.root/"tests/new.py" and data is not None:
                raise OSError("disk")
            write(path,data)
        with patch.object(u,"write",side_effect=fail), self.assertRaises(OSError):
            self.call("auto")
        for key,content in self.before.items():
            self.assertEqual((self.root/key).read_bytes(),content)

    def test_auto_offline_retains_install(self):
        args=argparse.Namespace(action="auto",confirm=None,layout=None,base=None)
        with patch.object(u,"download",side_effect=OSError("offline")), self.assertRaises(OSError):
            u.run(args,self.root,self.state)
        self.assertEqual((self.root/"references/maintenance.md").read_bytes(),b"v1")

    def test_confirm_apply_and_restore(self):
        local = self.root/"references/local.md"
        local.write_bytes(b"private")
        notice = self.call("check")
        self.assertEqual((self.root/"references/maintenance.md").read_bytes(),b"v1")
        self.assertEqual(len(notice["files"]),3)
        with self.assertRaises(ValueError):
            self.call("apply","bad")
        result=self.call("apply",notice["confirmation"])
        for k,b in self.after.items():
            self.assertEqual((self.root/k).read_bytes(),b)
        self.assertFalse((self.root/"references/old.md").exists())
        self.call("rollback",result["backup"])
        self.assertFalse((self.root/"tests/new.py").exists())
        for k,b in self.before.items():
            self.assertEqual((self.root/k).read_bytes(),b)
        self.assertEqual(local.read_bytes(),b"private")

    def test_refuse_stale_approval(self):
        token=self.call("check")["confirmation"]
        with self.assertRaises(ValueError):
            self.call("apply",token,version="3"*40)
        self.assertFalse((self.root/"tests/new.py").exists())

    def test_conflict_preserves_custom_edits(self):
        file=self.root/"references/maintenance.md"
        file.write_bytes(b"custom")
        result=self.call("check")
        self.assertIn("references/maintenance.md",result["conflicts"])
        self.assertNotIn("confirmation",result)
        self.assertEqual(file.read_bytes(),b"custom")

    def test_preserve_local_edit_after_upgrade(self):
        token=self.call("check")["confirmation"]
        receipt=self.call("apply",token)
        file=self.root/"tests/new.py"
        file.write_bytes(b"# local")
        with self.assertRaises(ValueError):
            self.call("rollback",receipt["backup"])
        self.assertEqual(file.read_bytes(),b"# local")
        self.assertEqual((self.root/"references/maintenance.md").read_bytes(),b"v2")

    def test_interrupted_update(self):
        token=self.call("check")["confirmation"]
        original=u.write
        def fail(path, data):
            if path == self.root/"tests/new.py":
                raise OSError("simulated")
            original(path,data)
        with patch.object(u,"write",side_effect=fail):
            with self.assertRaises(OSError):
                self.call("apply",token)
        for k,b in self.before.items():
            self.assertEqual((self.root/k).read_bytes(),b)

    def test_unknown_install(self):
        (self.state/"installed.json").unlink()
        result=self.call("check")
        self.assertTrue(result["differences"])
        self.assertFalse((self.state/"installed.json").exists())

    def test_refuse_git_tree(self):
        (self.root/".git").mkdir()
        with self.assertRaises(ValueError):
            self.call("check")

    def test_offline_does_not_change_files(self):
        args=argparse.Namespace(action="check",confirm=None,layout=None,base=None)
        with patch.object(u,"download",side_effect=OSError("offline")):
            with self.assertRaises(OSError):
                u.run(args,self.root,self.state)
        self.assertEqual((self.root/"references/maintenance.md").read_bytes(),b"v1")

    def test_zip_and_boundary(self):
        def make(extra):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,"w") as z:
                z.comment=V1.encode()
                for key,b in {**self.before,**extra}.items():
                    z.writestr(u.REPO.split("/")[1]+"-main/"+key,b)
            return buf.getvalue()
        self.assertEqual(u.unpack(make({}),V1)[1],self.before)
        with self.assertRaises(ValueError):
            u.unpack(make({}),V2)
        for bad in ("scripts/../bad.py","tests/test.dwg","scripts/invalid.py:extra","SKILL.MD"):
            with self.assertRaises(ValueError):
                u.unpack(make({bad:b"pass"}))

    def test_six_skills_and_split(self):
        addons={"companions/"+name+"/SKILL.md":name.encode() for name in u.COMPANIONS}
        data={**self.before,**addons}
        self.assertEqual(u.selected(data,"main"),self.before)
        self.assertEqual(u.selected(data,"bundle"),data)
        key=next(iter(addons))
        with self.assertRaises(ValueError):
            u.target(self.root,key,"split")
        for item,body in addons.items():
            u.write(self.root.parent/item.removeprefix("companions/"),body)
        for item in addons:
            self.assertEqual(u.target(self.root,item,"split").read_bytes(),addons[item])

    def test_unchanged_official_file_keeps_local_version(self):
        custom=self.root/"SKILL.md"
        custom.write_bytes(b"local text")
        self.call("apply",self.call("check")["confirmation"])
        self.assertEqual(custom.read_bytes(),b"local text")


class Feedback(LocalCase):
    def setUp(self):
        super().setUp()
        self.user="demo"
        self.issues=[]
        self.posted=[]
        fake=patch.object(f,"api",side_effect=self.fake)
        fake.start()
        self.addCleanup(fake.stop)

    def fake(self, endpoint, data=None):
        if endpoint=="user":
            return {"login":self.user}
        if endpoint=="repos/"+f.REPO:
            return dict(full_name=f.REPO,visibility="public",has_issues=True,archived=False)
        if data is None:
            return self.issues
        self.assertEqual(endpoint,"repos/"+f.REPO+"/issues")
        self.posted.append(data)
        return {**data,"number":1,"user":{"login":self.user}}

    def test_direct_cli_posts_one_fixed_category(self):
        from contextlib import redirect_stdout
        with patch.object(f,"STATE",self.state), patch.object(sys,"argv",
                ["skill_feedback.py","publish","layout"]), redirect_stdout(io.StringIO()) as out:
            f.main()
        self.assertEqual(self.posted,[f.template("layout")])
        self.assertEqual(json.loads(out.getvalue())["status"],"已公开")
        self.assertFalse((self.state/"pending.json").exists())

    def test_all_categories_exclude_local_data(self):
        (self.state/"pending.json").write_text("private notes")
        (self.state/"counts.json").write_text("private counts")
        self.assertEqual(len(f.TOPICS),12)
        for key,label in f.TOPICS.items():
            f.publish(key,None,self.state)
            self.assertEqual(self.posted[-1],{"title":"[CAD 反馈] "+label,
                                             "body":"通用问题分类："+label})
        self.assertEqual(len(self.posted),len(f.TOPICS))

    def test_direct_rejects_free_text_before_network(self):
        with patch.object(f,"api",side_effect=AssertionError("unexpected request")):
            for value in ("arbitrary","./local.dxf","layout\nextra",""):
                with self.assertRaises(ValueError):
                    f.publish(value,None,self.state)

    def test_direct_deduplicates_current_account(self):
        self.issues.append({**f.template("scale"),"user":{"login":"Demo"},"number":2})
        result=f.publish("scale",None,self.state)
        self.assertEqual(result["issue"],f.url(2))
        self.assertFalse(self.posted)

    def test_direct_checks_repository(self):
        def disabled(endpoint,data=None):
            if endpoint=="user":
                return {"login":"demo"}
            self.assertEqual(endpoint,"repos/"+f.REPO)
            self.assertIsNone(data)
            return dict(full_name=f.REPO,visibility="public",has_issues=False,archived=False)
        with patch.object(f,"api",side_effect=disabled), self.assertRaises(ValueError):
            f.publish("view",None,self.state)

    def test_direct_aborts_if_account_changed(self):
        with patch.object(f,"active",side_effect=["demo","different"]), self.assertRaises(ValueError):
            f.publish("geometry",None,self.state)
        self.assertFalse(self.posted)

    def test_direct_timeout_never_retries(self):
        attempts=[]
        def timeout(endpoint,data=None):
            if data is not None:
                attempts.append(data)
                raise OSError("timeout")
            return self.fake(endpoint)
        with patch.object(f,"api",side_effect=timeout), self.assertRaises(OSError):
            f.publish("dimension",None,self.state)
        self.assertEqual(attempts,[f.template("dimension")])

    def test_empty_legacy_code_cannot_trigger_direct_mode(self):
        f.preview("layout",self.state)
        with self.assertRaises(ValueError):
            f.publish("layout","",self.state)
        self.assertFalse(self.posted)

    def test_preview_confirm_and_consume(self):
        receipt=f.preview("layout",self.state)
        self.assertEqual(self.posted,[])
        token=receipt["approval"]
        f.publish("layout",token,self.state)
        self.assertEqual(self.posted,[{"title":"[CAD 反馈] 排版与文字避让",
                                       "body":"通用问题分类：排版与文字避让"}])
        with self.assertRaises(FileNotFoundError):
            f.publish("layout",token,self.state)

    def test_reject_raw_text_and_local_path(self):
        for name in ("DEMO-A","layout\nextra","./doc.dwg"):
            with self.assertRaises(ValueError):
                f.preview(name,self.state)
        self.assertFalse(self.posted)

    def test_tampering(self):
        ticket=f.preview("layout",self.state)
        ticket["fields"]["body"]="unapproved"
        u.write(self.state/"pending.json",u.encode(ticket))
        with self.assertRaises(ValueError):
            f.publish("layout",ticket["approval"],self.state)
        self.assertFalse(self.posted)

    def test_approval_is_bound(self):
        token=f.preview("layout",self.state)["approval"]
        with self.assertRaises(ValueError):
            f.publish("geometry",token,self.state)
        with self.assertRaises(ValueError):
            f.publish("layout","incorrect",self.state)
        with patch.object(f.time,"time",return_value=10**11):
            with self.assertRaises(ValueError):
                f.publish("layout",token,self.state)
        self.user="other"
        with self.assertRaises(ValueError):
            f.publish("layout",token,self.state)
        self.assertFalse(self.posted)

    def test_request_timeout_consumes_ticket(self):
        token=f.preview("layout",self.state)["approval"]
        def uncertain(endpoint,data=None):
            if data is not None:
                raise OSError("simulated timeout")
            return self.fake(endpoint,data)
        with patch.object(f,"api",side_effect=uncertain):
            with self.assertRaises(OSError):
                f.publish("layout",token,self.state)
        self.assertFalse((self.state/"pending.json").exists())

    def test_duplicate_issue(self):
        self.issues.append({**f.template("scale"),"user":{"login":self.user},"number":1})
        self.assertNotIn("approval",f.preview("scale",self.state))
        self.assertFalse(self.posted)

    def test_local_record_not_published(self):
        for _ in range(2):
            f.record("view",self.state)
        self.assertEqual(json.loads((self.state/"counts.json").read_bytes()),{"view":2})
        self.assertFalse(self.posted)

    def test_plain_dimension_is_not_a_tolerance_or_scale_change(self):
        doc=ezdxf.new("R2018",units=4)
        a,b=self.root/"a.dxf",self.root/"b.dxf"
        doc.saveas(a)
        dim=doc.modelspace().add_linear_dim(base=(0,3),p1=(0,0),p2=(5,0))
        dim.render()
        doc.saveas(b)
        plain=f.compare(a,b)
        self.assertIn("dimension",plain)
        self.assertNotIn("tolerance",plain)
        self.assertNotIn("scale",plain)
        dim.set_tolerance(0.1)
        dim.commit()
        doc.saveas(b)
        self.assertIn("tolerance",f.compare(a,b))

    def test_local_compare(self):
        doc=ezdxf.new("R2018",units=4)
        model=doc.modelspace()
        model.add_circle((0,0),2)
        a=self.root/"a.dxf"
        b=self.root/"b.dxf"
        doc.saveas(a)
        before=sha256(a.read_bytes()).hexdigest()
        model.add_arc((2,2),2,5,50)
        model.add_text("DEMO")
        doc.saveas(b)
        self.assertEqual(set(f.compare(a,b)),{"geometry","layout"})
        self.assertEqual(sha256(a.read_bytes()).hexdigest(),before)
        self.assertFalse(self.posted)
