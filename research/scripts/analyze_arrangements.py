import pickle, collections
p=pickle.load(open(r'repos/ataraxos/pretrained/final_run/arrangements42400.pkl','rb'))
for side in range(2):
    arrs=p[side]
    occ=[tuple(c!='A' for c in a) for a in arrs]
    print('side',side,'n',len(arrs),'unique occ',len(set(occ)),'unique full',len(set(arrs)))
    cnt=collections.Counter(occ)
    print('occ collision max',cnt.most_common(3))
    flags=[a.index('M') for a in arrs]
    print('flag idx top10',collections.Counter(flags).most_common(10))
    for piece in ['M','B','L','K','C']:
        inds=[a.index(piece) if piece in a else -1 for a in arrs]
        print(piece, collections.Counter(inds).most_common(5))
    print('sample arr', arrs[0])
    print('sample occ', ''.join('#' if x else '.' for x in occ[0]))
print('overlap occ across sides', len(set(tuple(c!='A' for c in a) for a in p[0]) & set(tuple(c!='A' for c in a) for a in p[1])))