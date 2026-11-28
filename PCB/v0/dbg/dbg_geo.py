import sys
sys.path.insert(0, '/Users/huangyifu/Documents/Projects/BabyLog/PCB')
src = open('gen_babylog.py').read()
HOOK = '''
    if True:
        import pickle
        final = pickle.load(open('dbg/route_final_placed.pkl','rb'))
        allpads, net2pads = build_pads()
        bodies = body_obstacles()
        fpc = [p for p in allpads if p["ref"]=="FPC1" and p["pin"] in
               ("3","4","5","6","7","8","1","2")]
        for p in fpc:
            print("FPC1.%s net=%s pad=(%.3f,%.3f) hw/hh=(%.3f,%.3f) thru=%s" %
                  (p["pin"], p["net"], p["cx"], p["cy"], p["hw"], p["hh"], p["thru"]))
        print("FPC_STUB_TY =", FPC_STUB_TY)
        print("GND/3V3 口区过孔 (x -6..0, y 28..38):")
        for s in final:
            if s[0]==s[2] and s[1]==s[3] and -6.5<=s[0]<=0.5 and 28<=s[1]<=38:
                print("  VIA net=%s (%.3f,%.3f)" % (s[6], s[0], s[1]))
        print("SCK/SDA/NCS/NDC 相关全部过孔:")
        for s in final:
            if s[0]==s[2] and s[1]==s[3] and s[6] in ("EPD_SCK","EPD_SDA","EPD_NCS","EPD_NDC"):
                print("  VIA net=%s (%.3f,%.3f)" % (s[6], s[0], s[1]))
        return
'''
old = '    for it in range(MAX_ITER):\n        if it:'
assert src.count(old) == 1
src = src.replace(old, HOOK + old)
exec(compile(src, 'gen_babylog.py', 'exec'))
