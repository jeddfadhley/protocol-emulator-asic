"""Facts and structure must not move on the Why page. Run from the repository root."""
import re,sys,html
from collections import Counter
bad=0
def same(name,x,y,order=False):
    global bad
    if order and x==y or not order and Counter(x)==Counter(y): return
    bad+=1; print("CHANGED",name,"\n  lost:",list((Counter(x)-Counter(y)))[:8],"\n  new:",list((Counter(y)-Counter(x)))[:8], "" if Counter(x)!=Counter(y) else "(order)")
def words(s,md):
    s=re.sub(r"<!--.*?-->|<(script|style|svg|pre|code)\b.*?</\1>|```.*?```"," ",s,flags=re.S)
    if md: s=re.sub(r"!\[[^\]]*\]\([^)]*\)","",s); s=re.sub(r"\[([^\]]*)\]\([^)]*\)",r"\1",s); s="\n".join(l for l in s.split("\n") if not l.startswith(("#","|")))
    s=re.sub(r"</(p|li|h\d|figcaption|div|button|label|summary|td|th|dt|dd)>",". ",s)
    return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]+>","",s))).replace("*","")
for f,o,md in (("docs/judges.md","build/voice/judges.original.md",True),("docs/site/play.html","build/voice/play.original.html",False)):
    a,b=open(o).read(),open(f).read(); print("==",f)
    inline=r"</?(?:b|strong|em|i)>"
    tags=lambda s:re.findall(r"<[^>]+>",re.sub(inline,"",s))
    same("tags and attributes",tags(a),tags(b),True)
    for n,r in (("headings",r"^#+ [^\n]*$|<h\d.*?</h\d>"),("links",r"\]\(([^)]+)\)"),("comments",r"<!--.*?-->"),("code",r"```.*?```|<pre.*?</pre>|<code.*?</code>|`[^`\n]+`"),("buttons, labels and options",r"<(?:button|label|option)\b.*?</(?:button|label|option)>"),("images",r"!\[[^\]]*\]\([^)]*\)")):
        same(n,re.findall(r,a,re.S|re.M),re.findall(r,b,re.S|re.M))
    wa,wb=words(a,md),words(b,md)
    same("numbers",re.findall(r"\d[\d,.]*\d|\d",wa),re.findall(r"\d[\d,.]*\d|\d",wb))
    for n,w in (("original",wa),("now",wb)):
        k=[len(x.split()) for x in re.split(r"(?<=[.?!])\s+",w) if len(x.split())>1]
        print(f"  {n}: {len(w.split())} words, {len(k)} sentences, average {sum(k)/len(k):.1f}, {sum(i<=6 for i in k)} of 6 words or fewer, {sum(i>25 for i in k)} over 25, {w.count('?')} questions")
print("FACTS OK" if not bad else f"{bad} kinds of fact changed"); sys.exit(bool(bad))
