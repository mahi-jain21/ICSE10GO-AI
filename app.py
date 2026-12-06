import streamlit as st
import sqlite3, json, hashlib, secrets, hmac, os
from pathlib import Path
import pandas as pd
st.set_page_config(page_title='ICSE10GO-AI',page_icon='🎓',layout='wide')
BASE=Path(__file__).parent
DATA=json.loads((BASE/'syllabus.json').read_text())
DB=os.environ.get('ICSE_DB',str(BASE/'learning.db'))
def query(sql,args=(),write=False):
 with sqlite3.connect(DB,timeout=15) as c:
  c.row_factory=sqlite3.Row
  r=c.execute(sql,args)
  return r.lastrowid if write else [dict(x) for x in r.fetchall()]
for sql in ['CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, name TEXT, role TEXT, salt TEXT, password TEXT)','CREATE TABLE IF NOT EXISTS links(student INTEGER, viewer INTEGER, PRIMARY KEY(student,viewer))','CREATE TABLE IF NOT EXISTS invites(code TEXT PRIMARY KEY, student INTEGER, role TEXT)','CREATE TABLE IF NOT EXISTS progress(student INTEGER, topic INTEGER, stages TEXT, notes TEXT, PRIMARY KEY(student,topic))','CREATE TABLE IF NOT EXISTS tests(id INTEGER PRIMARY KEY, teacher INTEGER, topic INTEGER, question TEXT, answer TEXT)','CREATE TABLE IF NOT EXISTS attempts(student INTEGER, test INTEGER, response TEXT, score INTEGER, PRIMARY KEY(student,test))']:
 query(sql,write=True)
def digest(p,s):return hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(s),600000).hex()
st.title('🎓 ICSE10GO-AI');st.caption('Study smarter · Know your preparation')
if 'user' not in st.session_state:
 a,b=st.tabs(['Sign in','Create account'])
 with a:
  with st.form('login'):
   u=st.text_input('Username');pw=st.text_input('Password',type='password');go=st.form_submit_button('Sign in')
  if go:
   found=query('SELECT * FROM users WHERE username=?',(u.strip().lower(),))
   if found and hmac.compare_digest(found[0]['password'],digest(pw,found[0]['salt'])):
    st.session_state.user={k:found[0][k] for k in ['id','name','role']};st.rerun()
   else:st.error('Invalid login')
 with b:
  with st.form('register'):
   name=st.text_input('Display name');u=st.text_input('Choose username');role=st.selectbox('Account type',['Student','Teacher','Parent']);pw=st.text_input('Choose password (at least 10 characters)',type='password');go=st.form_submit_button('Create account')
  if go:
   if not name.strip() or not u.strip() or len(pw)<10:st.error('Complete all fields and choose a longer password.')
   else:
    salt=secrets.token_hex(16)
    try:query('INSERT INTO users(username,name,role,salt,password) VALUES(?,?,?,?,?)',(u.strip().lower(),name.strip(),role,salt,digest(pw,salt)),True);st.success('Account created. Sign in using your username.')
    except sqlite3.IntegrityError:st.error('Username already taken.')
 st.stop()
user=st.session_state.user;uid=user['id'];role=user['role']
st.sidebar.write(f"**{user['name']}** · {role}")
if st.sidebar.button('Sign out'):del st.session_state.user;st.rerun()
if role=='Student':
 student=uid
 with st.sidebar.expander('Connect parent or teacher'):
  target=st.selectbox('Invite role',['Parent','Teacher'])
  if st.button('Create one-time invite'):
   code=secrets.token_urlsafe(18);query('INSERT INTO invites VALUES(?,?,?)',(code,uid,target),True);st.code(code);st.caption('Share privately with the intended adult.')
  for v in query('SELECT users.id, name, role FROM links JOIN users ON users.id=viewer WHERE student=?',(uid,)):
   if st.button('Remove '+v['name'],key=f"remove{v['id']}"):query('DELETE FROM links WHERE student=? AND viewer=?',(uid,v['id']),True);st.rerun()
else:
 with st.sidebar.form('connect'):
  code=st.text_input('Student invitation code');go=st.form_submit_button('Connect')
 if go:
  with sqlite3.connect(DB) as c:
   c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT student FROM invites WHERE code=? AND role=?',(code.strip(),role)).fetchone()
   if r:c.execute('INSERT OR IGNORE INTO links VALUES(?,?)',(r[0],uid));c.execute('DELETE FROM invites WHERE code=?',(code.strip(),));st.success('Connected')
   else:st.error('Invalid or used invitation')
 students=query('SELECT users.id,name FROM links JOIN users ON users.id=student WHERE viewer=?',(uid,))
 if not students:st.info('Ask a student for a private invitation code.');st.stop()
 student=st.sidebar.selectbox('Student',[x['id'] for x in students],format_func=lambda i:next(x['name'] for x in students if x['id']==i))
STAGES=['Studied','Understood well','Revision done','10-year papers','Workbook practice','Final revision']
progress={x['topic']:x for x in query('SELECT * FROM progress WHERE student=?',(student,))}
attempts=query('SELECT attempts.*,tests.topic,tests.question FROM attempts JOIN tests ON tests.id=attempts.test WHERE student=?',(student,))
subjects=sorted(set(x['subject'] for x in DATA));page=st.sidebar.radio('Menu',['Dashboard','Syllabus & revision','Assessments'])
if page=='Dashboard':
 a,b,c=st.columns(3);a.metric('Syllabus topics',len(DATA));b.metric('Study activity',f"{sum(sum(json.loads(x['stages'])) for x in progress.values())/(len(DATA)*6):.0%}");c.metric('Assessment accuracy',f"{sum(x['score'] for x in attempts)/len(attempts):.0%}" if attempts else 'Not assessed')
 st.subheader('Subject progress')
 for sub in subjects:
  ids=[i for i,x in enumerate(DATA) if x['subject']==sub];v=sum(sum(json.loads(progress[i]['stages'])) for i in ids if i in progress)/(6*len(ids));st.write(f'**{sub}** · {v:.0%} activity');st.progress(v)
 st.caption('Activity is self-reported. Assessment accuracy reflects attempted teacher questions only, not predicted board marks.')
elif page=='Syllabus & revision':
 sub=st.selectbox('Subject',subjects);chap=st.selectbox('Chapter',list(dict.fromkeys(x['chapter'] for x in DATA if x['subject']==sub)));ids=[i for i,x in enumerate(DATA) if x['subject']==sub and x['chapter']==chap];i=st.selectbox('Topic',ids,format_func=lambda i:DATA[i]['topic']);old=progress.get(i,{});vals=json.loads(old.get('stages','[false,false,false,false,false,false]'))
 if role=='Student':
  with st.form(f'topic{i}'):
   vals=[st.checkbox(s,value=v) for s,v in zip(STAGES,vals)];notes=st.text_area('My revision notes',value=old.get('notes',''));go=st.form_submit_button('Save progress')
  if go:query('INSERT OR REPLACE INTO progress VALUES(?,?,?,?)',(uid,i,json.dumps(vals),notes),True);st.success('Saved')
 else:
  for s,v in zip(STAGES,vals):st.write(('✅ ' if v else '⬜ ')+s)
 st.subheader('Topics pending revision');st.dataframe([{'Chapter':x['chapter'],'Topic':x['topic']} for j,x in enumerate(DATA) if x['subject']==sub and not json.loads(progress.get(j,{}).get('stages','[false,false,false,false,false,false]'))[2]],hide_index=True)
else:
 if role=='Teacher':
  st.subheader('Create a short-answer assessment');i=st.selectbox('Topic',range(len(DATA)),format_func=lambda i:DATA[i]['subject']+' / '+DATA[i]['topic'])
  with st.form('test'):
   q=st.text_area('Question');a=st.text_input('Expected short answer');go=st.form_submit_button('Publish to linked students')
  if go and q.strip() and a.strip():query('INSERT INTO tests(teacher,topic,question,answer) VALUES(?,?,?,?)',(uid,i,q,a),True);st.success('Published')
 if role=='Student':
  tests=query('SELECT tests.* FROM tests JOIN links ON links.viewer=tests.teacher WHERE links.student=?',(uid,));done={x['test'] for x in attempts}
  for t in tests:
   if t['id'] in done:continue
   with st.form(f"test{t['id']}"):
    st.write(t['question']);r=st.text_input('Your answer');go=st.form_submit_button('Submit')
   if go and r.strip():
    score=int(' '.join(r.casefold().split())==' '.join(t['answer'].casefold().split()));query('INSERT OR IGNORE INTO attempts VALUES(?,?,?,?)',(uid,t['id'],r,score),True);st.rerun()
 st.subheader('Assessment history');st.dataframe([{'Topic':DATA[x['topic']]['topic'],'Question':x['question'],'Answer':x['response'],'Result':'Matched' if x['score'] else 'Needs review'} for x in attempts],hide_index=True);st.caption('Prototype uses exact short-answer matching, not AI grading. Equivalent answers may need teacher review.')
