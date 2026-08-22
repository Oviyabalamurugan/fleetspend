import runpy, glob, sys
errs = []
for p in sorted(glob.glob('tests/test_*.py')):
    print('RUNNING', p)
    try:
        runpy.run_path(p, run_name='__main__')
        print('OK', p)
    except Exception as e:
        print('ERROR in', p, e)
        import traceback; traceback.print_exc()
        errs.append((p,str(e)))
if errs:
    print('\nSOME TESTS FAILED')
    sys.exit(1)
else:
    print('\nALL TESTS PASSED')
