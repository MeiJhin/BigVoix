import numpy as np, struct
def read(path):
    with open(path,'rb') as f: data=f.read()
    pos=12; fmt=None
    while pos<len(data)-8:
        cid=data[pos:pos+4]; sz=struct.unpack('<I',data[pos+4:pos+8])[0]
        if cid==b'fmt ': fmt=struct.unpack('<HHIIHH',data[pos+8:pos+24])
        if cid==b'data':
            raw=data[pos+8:pos+8+sz]; break
        pos+=8+sz+(sz&1)
    tag,ch,sr,_,_,bits=fmt
    if tag==3 or (tag==0xFFFE and bits==32 and False): a=np.frombuffer(raw,'<f4')
    elif tag==0xFFFE and bits==32: a=np.frombuffer(raw,'<f4')
    elif bits==24:
        b=np.frombuffer(raw,np.uint8).reshape(-1,3)
        a=((b[:,0].astype(np.int32)<<8)|(b[:,1].astype(np.int32)<<16)|(b[:,2].astype(np.int32)<<24))/2**31
    elif bits==16: a=np.frombuffer(raw,'<i2')/32768.
    else: raise ValueError(fmt)
    a=a[:len(a)//ch*ch].reshape(-1,ch).astype(np.float64)
    return sr,a
