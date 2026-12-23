import unittest,tempfile,copy,subprocess,sys
from pathlib import Path
from gate.engine import rules,validate,binding,records,decide
from gate.check import compute
from gate.reviewer import prompt,load,signed
from study.verify import verify_pair,compute as summary, E
from study.run import ROOT,cases
def ev(k):return load(E/'frozen'/k/'evidence.json')
def session(k):return load(E/'session'/k/'review.json')
class TestRelease(unittest.TestCase):
    def test_bundle(self):
        with tempfile.TemporaryDirectory() as t:
            repo=Path(t)/"case.git"
            subprocess.run(['git','clone','--bare','-q',str(ROOT/'study/cases.bundle'),str(repo)],check=True)
            parents=subprocess.check_output(['git','-C',str(repo),'rev-list','--all','--parents']).decode().splitlines()
            self.assertEqual(len(parents),49)
            self.assertEqual(set(p for p in parents if ' ' in p),{r['head']+' '+r['base'] for r in cases()})
    def test_complete(self):
        rows,s=summary()
        self.assertEqual(len(rows),48)
        self.assertEqual(s["order"],{"AB":24,"BA":24})
        self.assertEqual(s["all"]["B"]["TP"],14)
        self.assertEqual(s["reserved"]["A"]["n"],16)
    def test_package_tamper(self):
        x=ev('R01');x["archive"]["sha"]="f"*64
        self.assertTrue(any(i['code']=='FILE' for i in rules(x)))
    def test_duplicate_package_entry(self):
        x=ev('R01');x["archive"]["count"]=2
        self.assertTrue(rules(x))
    def test_missing_validation(self):
        x=ev('R01');x.pop("record")
        self.assertTrue(rules(x))
    def test_missing_test(self):
        x=ev('R01');del x["manifest"]["tests"]["mesh"]
        self.assertIn('TEST',[i['code'] for i in rules(x)])
    def test_stale_head(self):
        x=ev('R01');x["checkout"]=x["base"]
        self.assertIn('BIND',[i["code"] for i in rules(x)])
    def test_failed_retry(self):
        x=ev('R01');x["manifest"]["attempts"][-1]["state"]="failed"
        self.assertIn('ATTEMPT',[i["code"] for i in rules(x)])
    def test_stale_review(self):
        x=ev('R01');x["size"]+=1
        self.assertTrue(validate(session('R01'),x))
    def test_version_fix(self):
        for key in ['R23','R42']:
            self.assertTrue(rules(ev(key),'1.0'))
            self.assertFalse(rules(ev(key),'1.1'))
        for key in ['R38','R03','R10']:
            self.assertTrue(rules(ev(key),'1.1'))
    def test_location(self):
        x=ev('R01');note=session('R01');note["line"]=1
        self.assertTrue(validate(note,x))
    def test_manual_override(self):
        for key,expected in [('R24','pass'),('R38','block')]:
            x=ev(key);r=session(key)
            decision=dict(head=x["head"],review=binding(r),decision="pass",reviewer="UNIT TEST",reason="Fixture only",at="TEST")
            self.assertEqual(decide(x,rules(x),r,decision),expected)
            decision['head']=x['base']
            self.assertNotEqual(decide(x,rules(x),r,decision),"pass")
    def test_no_review_no_release(self):
        self.assertEqual(decide(ev('R01'),[],None),'review')
    def test_demo_not_accepted(self):
        self.assertEqual(compute(E/'frozen/R01',ev('R01')['head'],session('R01'))['action'],'review')
    def test_wrong_commit_throws(self):
        with self.assertRaises(ValueError):compute(E/'frozen/R01',ev('R01')['base'])
    def test_model_payload_has_no_labels(self):
        for item in cases():
            text=prompt(E/'frozen'/item['id'])
            for term in ['"expected":','"family":','"split":','"verdict":','"failures":','"risk":']:
                self.assertNotIn(term,text)
    def test_cli_three_states(self):
        for key,code in [('R38',1),('R01',2)]:
            with tempfile.TemporaryDirectory() as d:
                p=subprocess.run([sys.executable,'-B','-m','gate.check','--folder',str(E/'frozen'/key),'--head',ev(key)['head'],'--out',str(Path(d)/'out.json')],cwd=ROOT,capture_output=True)
                self.assertEqual(p.returncode,code,p.stderr)
    def test_live_schema_fixture_only(self):
        # Isolated field-shape unit test, no model result is persisted.
        k='R01';r=dict(session(k),source='live')
        self.assertEqual(compute(E/'frozen'/k,ev(k)['head'],r)['action'],'pass')
if __name__=='__main__':unittest.main()
