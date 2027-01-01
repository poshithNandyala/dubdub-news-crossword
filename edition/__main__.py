"""Offline verification is the default. Recording a new game requires an explicit command."""
import sys

def main():
    cmd=sys.argv[1] if len(sys.argv)>1 else 'help'
    if cmd=='author':
        from .author import author
        author()
    elif cmd=='lock':
        from .run import lock
        lock()
    elif cmd=='play':
        from .run import evaluate
        evaluate()
    elif cmd=='verify':
        from .verify import verify
        verify('--private' in sys.argv)
    elif cmd=='report':
        from .report import create
        create()
    else:
        print("python -m edition verify [--private] | report | author | lock | play")

if __name__=='__main__':
    main()

