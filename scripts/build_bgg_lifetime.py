#!/usr/bin/env python3
"""Aggregate every available daily BGG archive CSV; publish compact lifetime stats."""
import csv, io, json, math, os, re, subprocess, tempfile, datetime, pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/"assets"/"bgg-lifetime"
OUT.mkdir(parents=True,exist_ok=True)
STATE=OUT/"state.json"
SOURCE="https://github.com/beefsack/bgg-ranking-historicals.git"
def git(*args, cwd=None):
    return subprocess.check_output(["git",*args],cwd=cwd)
def positive(v):
    try:
        n=int(v)
        return n if n>0 else None
    except (ValueError,TypeError): return None
def process(data,date,stats):
    reader=csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    required={"ID","Name","Year","Rank","URL","Thumbnail"}
    if not required.issubset(reader.fieldnames or []): raise ValueError("Invalid schema "+date)
    seen={}
    for row in reader:
        id=positive(row.get("ID"))
        if not id: continue
        rank=positive(row.get("Rank"))
        if rank is None: continue
        # Resolve duplicates deterministically; count one observation per ID/day.
        if id not in seen or rank<seen[id][0]: seen[id]=(rank,row)
    if not seen: raise ValueError("No ranked records "+date)
    for id,(rank,row) in seen.items():
        key=str(id)
        if key not in stats:
            stats[key]=[row["Name"],row["Year"],row["URL"],row["Thumbnail"],date,rank,date,rank,rank,date,rank,date,0,0,0]
        s=stats[key]
        s[0:4]=[row["Name"],row["Year"],row["URL"],row["Thumbnail"] or s[3]]
        s[6:8]=[date,rank]
        if rank<s[8]: s[8:10]=[rank,date]
        if rank>s[10]: s[10:12]=[rank,date]
        s[12]+=1; s[13]+=rank; s[14]+=rank*rank
    return len(seen)
def main():
    with tempfile.TemporaryDirectory() as tmp:
        # Shallow checkout with no worktree: compressed git objects, not 16 GB of CSV files.
        git("clone","--depth=1","--no-checkout","--single-branch","--branch","master",SOURCE,tmp)
        listing=git("ls-tree","-r","HEAD",cwd=tmp).decode().splitlines()
        files={}
        for line in listing:
            meta,name=line.split("\t",1)
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.csv",name): files[name[:-4]]=meta.split()[2]
        if not files: raise RuntimeError("Empty source tree")
        state=json.loads(STATE.read_text()) if STATE.exists() else {}
        done=state.get("files",{}); stats=state.get("games",{})
        if state.get("version")!=1 or any(files.get(d)!=sha for d,sha in done.items()) or any(d<max(done,default="") and d not in done for d in files):
            done={};stats={}
        pending=sorted(set(files)-set(done))
        for i,date in enumerate(pending,1):
            n=process(git("show","HEAD:"+date+".csv",cwd=tmp),date,stats)
            done[date]=files[date]
            if i%50==0 or i==len(pending): print(f"{i}/{len(pending)} {date}: {n} ranked",flush=True)
        if not pending and (OUT/"stats.csv").exists() and (OUT/"meta.json").exists(): return
        with (OUT/"stats.csv").open("w",encoding="utf-8",newline="") as f:
            w=csv.writer(f)
            w.writerow(["ID","Name","Year","Rank","URL","Thumbnail","FirstDate","FirstRank","LatestDate","LatestRank","BestRank","BestDate","WorstRank","WorstDate","DaysRanked","AverageRank","Volatility","RankGain","FromPeak"])
            for id,s in sorted(stats.items(),key=lambda x:x[1][7]):
                name,year,url,thumb,first,fr,last,lr,best,bd,worst,wd,n,total,squares=s
                avg=total/n
                w.writerow([id,name,year,lr,url,thumb,first,fr,last,lr,best,bd,worst,wd,n,round(avg,3),round(math.sqrt(max(0,squares/n-avg*avg)),3),fr-lr,lr-best])
        STATE.write_text(json.dumps({"version":1,"files":done,"games":stats},separators=(",",":"),ensure_ascii=False))
        (OUT/"meta.json").write_text(json.dumps({"source":SOURCE,"first":min(done),"latest":max(done),"snapshots":len(done),"games":len(stats),"generated":datetime.datetime.now(datetime.timezone.utc).isoformat(),"complete":len(done)==len(files)},indent=2))
if __name__=="__main__": main()
