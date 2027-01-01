"""Run with python -m crossword <command>."""
import sys
from .experiment import execute
from .storage import PRIVATE,ROOT

def main():
    cmd=sys.argv[1] if len(sys.argv)>1 else 'help'
    if cmd in ('smoke','freeze','train','run'):execute(cmd)
    elif cmd=="recover-coverage":
        from .coverage import repair
        repair()
    elif cmd=="verify":
        from .verify import verify
        from .storage import PUBLIC
        if not (PUBLIC/'development.json').exists():
            from .evidence import export
            for name in ('pilot','official'):
                export(name)
        verify('--private' in sys.argv)
    elif cmd=="report":
        from .report import publish_local
        publish_local()
    elif cmd=="collect":
        from .news import snapshot
        print(snapshot(sys.argv[2],directory=PRIVATE/'new-capture')['digest'])
    else:print("Commands: smoke | freeze | train | run | recover-coverage | collect YYYY-MM-DD | report | verify [--private]")

if __name__=='__main__':main()

