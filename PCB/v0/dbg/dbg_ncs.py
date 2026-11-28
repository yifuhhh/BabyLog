import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        final = pickle.load(open('dbg/route_final_placed.pkl','rb'))
        for nnet in ("EPD_NCS", "EPD_NDC"):
            print("== %s 最终路径 ==" % nnet)
            segs = [s for s in final if s[6] == nnet]
            for s in segs:
                print("  L%d (%.2f,%.2f)-(%.2f,%.2f) w=%.2f" %
                      (s[5], s[0], s[1], s[2], s[3], s[4]))
        print("== EPD_SCK 相关 RESERVED ==")
        for s in RESERVED:
            if s[6] and "EPD" in str(s[6]):
                print("  L%d (%.2f,%.2f)-(%.2f,%.2f)" % (s[5], s[0], s[1], s[2], s[3]))
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
