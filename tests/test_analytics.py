import json, math, unittest, tempfile, subprocess, sys
from pathlib import Path
import snlp_lab
from engine import InputError

CSV='length,frequency,class,score\n2,9,A,0.12\n3,8,A,0.20\n3,7,A,0.31\n4,8,A,0.18\n4,5,A,0.52\n5,6,A,0.40\n7,3,B,0.75\n8,2,B,0.91\n8,4,B,0.65\n9,3,B,0.82\n7,5,B,0.48\n9,2,B,0.96'

def call(op,**kwargs):
    p={'tool':'analytics','operation':op,'csv':CSV,'label':'class','positive':'B','score':'score','features':['length','frequency'],'k':3,'seed':42,'threshold':.5}
    return snlp_lab.analyse({**p,**kwargs})

class DataAnalyticsTests(unittest.TestCase):
    def test_stats(self):
        r=call('inspect');self.assertEqual(r['row_count'],12);self.assertEqual(r['numeric'],['length','frequency','score']);self.assertAlmostEqual(r['summary'][0][5],69/12);self.assertEqual(sum(r['histograms'][0]['counts']),12)
    def test_missing_and_invalid_csv(self):
        r=call('inspect',csv='x,tag\n1,a\n,b\n3,c');self.assertEqual(r['summary'][0][2],1);self.assertEqual(r['summary'][0][5],2)
        for bad in ['x,X\n1,2','x,y\n1','x\n"open','x,y\n1,2\n3']:
            with self.assertRaises(InputError):call('inspect',csv=bad)
    def test_sql(self):
        r=call('sql',query='SELECT class, COUNT(*) AS n, AVG(length) AS mean_length FROM dataset GROUP BY class ORDER BY class');self.assertEqual(r['records'],[['A',6,3.5],['B',6,8.]])
        self.assertEqual(call('inspect',csv=r['csv'])['row_count'],2)
        r=call('sql',csv='x,tag\n1,a\n,b',query='SELECT COUNT(x) AS valid FROM dataset');self.assertEqual(r['records'],[[1]])
    def test_sql_count_star(self):
        self.assertEqual(call('sql',query='SELECT COUNT(*) AS n FROM dataset')['records'],[[12]])
        self.assertEqual(call('sql',query='SELECT COUNT(*) AS n FROM dataset WHERE length > 5')['records'],[[6]])
        for query in ['SELECT COUNT(*) FROM sqlite_master','ATTACH DATABASE ":memory:" AS other','SELECT COUNT(*) FROM other.dataset']:
            with self.subTest(query=query),self.assertRaises(InputError):call('sql',query=query)
    def test_sql_rejects_writes_and_private_tables(self):
        for query in ['DROP TABLE dataset','DELETE FROM dataset','ATTACH DATABASE "/tmp/private.sqlite" AS other','SELECT * FROM sqlite_master','PRAGMA database_list','SELECT load_extension(\'x\')','SELECT randomblob(10000000)','SELECT * FROM dataset; DROP TABLE dataset','WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n) SELECT i FROM n']:
            with self.subTest(query=query),self.assertRaises(InputError):call('sql',query=query)
    def test_pr_ties_ap_and_threshold(self):
        r=call('pr',csv='class,score\nB,.9\nA,.8\nB,.8\nA,.2',threshold=.8)['pr'];self.assertEqual(r['selected'][1:5],[2,1,0,1]);self.assertEqual(len(r['points']),4);self.assertAlmostEqual(r['ap'],.5+.5*2/3)
        self.assertEqual(call('pr',csv='class,score\nB,.8\nA,.2',threshold=1)['pr']['selected'][5],None)
        with self.assertRaises(InputError):call('pr',csv='class,score\nB,.5\nB,.8')
    def test_knn_holdout_and_audit(self):
        r=call('knn');self.assertEqual(r,call('knn'));self.assertFalse(set(r['train_rows'])&set(r['test_rows']));self.assertEqual(len(r['train_rows'])+len(r['test_rows']),12);self.assertEqual(r['accuracy'],1)
        values=[float(CSV.splitlines()[i].split(',')[0]) for i in r['train_rows']];self.assertAlmostEqual(r['means'][0],sum(values)/len(values))
        for a,pred in zip(r['audit'],r['predictions']):
            self.assertEqual(sum(a['votes'].values()),3);self.assertEqual(a['row'],pred[0]);self.assertEqual(pred[3],a['votes'].get('B',0)/3)
            for n in a['neighbours']:
                self.assertIn(n['row'],r['train_rows']);self.assertAlmostEqual(n['distance'],math.sqrt(sum(n['contributions'])));self.assertAlmostEqual(n['distance'],math.dist(a['query'],n['coordinates']))
    def test_knn_manhattan_and_validation(self):
        r=call('knn',metric='manhattan',scale=False,k=1)
        for a in r['audit']:
            for n in a['neighbours']:self.assertEqual(n['distance'],sum(n['contributions']))
        for kwargs in [{'features':['class']},{'k':50},{'features':['frequency','missing']},{'csv':'length,frequency,class\n1,,A\n2,3,A\n4,5,B\n5,6,B'},{'csv':'length,frequency,class\n1,2,A\n2,3,B\n4,5,B'}]:
            with self.subTest(kwargs=kwargs),self.assertRaises(InputError):call('knn',**kwargs)
    def test_corpus(self):
        r=call('corpus',corpus={'text':'one two. three three four.','language':'en'});self.assertIn('mean_word_length',r['csv']);self.assertEqual(call('inspect',csv=r['csv'])['row_count'],2);self.assertIn('provenance',r)
    def test_python_audit(self):
        # Read the actual embedded script, not a separately maintained copy.
        js=(Path(__file__).resolve().parents[1]/'static/snlp.js').read_text();marker='const PY_AUDIT=';pos=js.index(marker)+len(marker);script,_=json.JSONDecoder().raw_decode(js[pos:]);
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);(path/'audit.py').write_text(script)
            for op in ('knn','pr'):
                r=call(op);(path/'run.json').write_text(json.dumps({'csv':CSV,'inspection':call('inspect'),'model':{'request':{'operation':op,'label':'class','positive':'B','score':'score','scale':True,'k':3,'metric':'euclidean'},'result':r}}))
                result=subprocess.run([sys.executable,str(path/'audit.py'),str(path/'run.json')],capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr);self.assertIn('AP:',result.stdout)

if __name__=='__main__':unittest.main()
