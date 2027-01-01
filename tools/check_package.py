"""Check a clean extracted tree or the tracked paths of a working tree."""
import os, re, subprocess, json
from pathlib import Path
from crossword.storage import ROOT

def paths(root):
    if (root/'.git').exists():
        raw=subprocess.check_output(['git','--no-optional-locks','ls-files','-z'],cwd=root)
        return [root/p.decode('utf8') for p in raw.split(b'\0') if p]
    skip={'.venv','.pytest_cache','__pycache__'}
    return [p for p in root.rglob('*') if p.is_file() and not skip.intersection(p.relative_to(root).parts)]

def inspect(root=ROOT):
    files=paths(root)
    if len(files)<20:
        raise ValueError('Use an extracted archive or stage the reviewed paths first.')
    findings=[]
    patterns=[rb'(?<![A-Za-z])(?:AQ\.[A-Za-z0-9_-]{32,}|AIza[\w-]{32,}|sk-(?:proj-)?[\w-]{32,}|gh[pousr]_[A-Za-z0-9]{30,})',
              rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
              rb'(?i)[a-z]:[\\/]Users[\\/][^\\/ ]+[\\/]',
              rb'(?i)(?:GEMINI_API_KEY|TAVILY_API_KEY|OPENAI_API_KEY)\s*=\s*[\w.-]{8,}',
              rb'"(?:body|sdk_http_response|access_token|refresh_token)"\s*:\s*"[^"]{100,}"']
    for p in files:
        rel=p.relative_to(root)
        if p.is_symlink() or any(x in rel.parts for x in ('private','.venv','.git','__pycache__')) or (p.name.startswith('.env') and p.name!='.env.example') or p.suffix in ('.pem','.key','.log','.pyc'):
            findings.append((str(rel),'private path'))
        data=p.read_bytes()
        for i,pat in enumerate(patterns):
            if re.search(pat,data):
                findings.append((str(rel),i))
    if findings:
        raise ValueError(f'Inspect flagged files and rule numbers {findings}')
    print(f'PASS {len(files)} tracked/package files checked for private paths, article bodies and common key formats.')

if __name__=='__main__':
    inspect()

