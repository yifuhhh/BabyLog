import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        final = pickle.load(open('dbg/route_final_placed.pkl','rb'))
        allpads, net2pads = build_pads()
        for nnet in ("EPD_NCS", "EPD_NDC", "EPD_SDA", "EPD_NRES"):
            bad = net_via_viol(nnet, final + RESERVED, allpads)
            print("%s: %d 违例 %s" % (nnet, len(bad), bad[:2]))
        # SCK 桩与 NCS 过孔距离手算
        stub = [s for s in final if s[6]=="EPD_SCK" and s[0]==s[2] == -3.75 and s[5]==1]
        stub2 = [s for s in final if s[6]=="EPD_SCK" and s[0]==s[2] and s[5]==1]
        print("SCK L1 竖直段:", stub2[:3])
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
