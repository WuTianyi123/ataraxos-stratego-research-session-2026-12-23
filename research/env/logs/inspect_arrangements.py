import pickle, pprint
fn = "pretrained/final_run/ema_arrangements42400.pkl"
a = pickle.load(open(fn, "rb"))
print("type:", type(a), "len:", len(a))
for i, x in enumerate(a):
    print(i, type(x), len(x), type(x[0]) if len(x) else None)
    print("  first repr:", repr(x[0])[:300] if len(x) else None)
print("first5:", [repr(x)[:80] for x in a[0][:5]])
