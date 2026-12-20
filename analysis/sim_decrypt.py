import sys, struct, logging, re, os
logging.disable(logging.CRITICAL)
from unicorn import *
from unicorn.arm64_const import *
from elftools.elf.elffile import ELFFile

SO = r'C:\Users\59792\WorkBuddy\2026-12-19-14-06-42\analysis\assets_wexguard_v8.so'
GUARD = r'C:\Users\59792\WorkBuddy\2026-12-19-14-06-42\analysis\assets_wexshinidie.guard'
OUT   = r'C:\Users\59792\WorkBuddy\2026-12-19-14-06-42\analysis\decrypted_output.bin'
raw = open(SO,'rb').read()
guard = open(GUARD,'rb').read()

LR = 0x7ffffff0
# ============ STEP 1: decode datadiv strings ============
mu0 = Uc(UC_ARCH_ARM64,UC_MODE_ARM)
mu0.mem_map(0,0x10000); mu0.mem_write(0,raw[:0x10000])
mu0.mem_map(0x200000,0x10000); mu0.reg_write(UC_ARM64_REG_SP,0x208000)
mu0.reg_write(UC_ARM64_REG_LR,LR); mu0.reg_write(UC_ARM64_REG_X0,0)
mu0.mem_write(0xc000,raw[0xb000:0xb000+0x5a7])
try: mu0.emu_start(0x1a44,LR,count=3000000)
except: pass
decoded_data=bytes(mu0.mem_read(0xc000,0x5a7))

STRS={}
for m in re.finditer(rb'[ -~]{3,}',decoded_data): STRS[0xc000+m.start()]=m.group().decode('latin1')

# ============ STEP 2: main emulation ============
mu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
e=ELFFile(open(SO,'rb'))
for seg in e.iter_segments():
    if seg['p_type']=='PT_LOAD':
        va,off,fsz,msz=seg['p_vaddr'],seg['p_offset'],seg['p_filesz'],seg['p_memsz']
        base=va&~0xFFF; size=((va+msz-base)+0xFFF)&~0xFFF
        try: mu.mem_map(base,size)
        except: pass
        mu.mem_write(va,raw[off:off+fsz])
mu.mem_write(0xc000,decoded_data)
mu.mem_map(0x1000000,0x400000)   # stack
TLS=0x3000000; mu.mem_map(TLS,0x1000)
mu.mem_write(TLS+0x28,struct.pack('<Q',0x1122334455667788))
mu.reg_write(UC_ARM64_REG_TPIDR_EL0,TLS)

def cstr(addr,n=200):
    if not addr or addr>0x60000000: return ''
    try: b=bytes(mu.mem_read(addr,n))
    except: return ''
    return b.split(b'\0')[0].decode('latin1','replace')

# ---- libc ----
PLT={0xd00:'atoi',0xd10:'cxa_fin',0xd20:'time',0xd30:'chkfail',0xd40:'strftime',
     0xd50:'strstr',0xd60:'strdup',0xd70:'strlen',0xd80:'localtime',0xd90:'malloc',
     0xda0:'free',0xdb0:'strcpy',0xdc0:'cxa_atexit'}
HEAP=0x2000000; mu.mem_map(HEAP,0x400000); hp=[HEAP+0x10000]
TM=0x5000000; mu.mem_map(TM,0x1000)
def libc_call(name):
    R=lambda r:mu.reg_read(r); W=lambda r,v:mu.reg_write(r,v)
    X0,X1,X2,X3=UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3
    if name=='time': W(X0,1766208000)
    elif name=='localtime':
        mu.mem_write(TM,b''.join(struct.pack('<i',v) for v in [0,21,2,20,11,126,0,353,0])); W(X0,TM)
    elif name=='strftime':
        buf=R(X0); mx=R(X1); s=b'20261220'[:max(0,mx-1)]; mu.mem_write(buf,s+b'\0'); W(X0,len(s))
    elif name=='strlen': W(X0,len(cstr(R(X0)).encode('latin1')))
    elif name=='malloc':
        sz=R(X0)&0xffffffff; p=hp[0]; hp[0]=(p+sz+0x20+15)&~15; W(X0,p)
    elif name in ('free','cxa_fin','cxa_atexit'): W(X0,0)
    elif name=='strcpy':
        src=cstr(R(X1)).encode('latin1'); mu.mem_write(R(X0),src+b'\0'); W(X0,R(X0))
    elif name=='strdup':
        src=cstr(R(X0)).encode('latin1'); p=hp[0]; hp[0]+=len(src)+0x20; mu.mem_write(p,src+b'\0'); W(X0,p)
    elif name=='atoi':
        try: W(X0,int(cstr(R(X0))))
        except: W(X0,0)
    elif name=='strstr': W(X0,0)
    elif name=='chkfail': print('!! chkfail')
    else: W(X0,0)

# ---- JNI object model ----
ENV=0x3100000; STUBS=0x3200000; VM=0x3400000
mu.mem_map(ENV,0x10000); mu.mem_map(STUBS,0x100000); mu.mem_map(VM,0x1000)
mu.mem_write(ENV,struct.pack('<Q',ENV+8))
mu.mem_write(VM,struct.pack('<Q',VM+8))
for i in range(600):
    mu.mem_write(ENV+8+i*8,struct.pack('<Q',STUBS+i*8))
    mu.mem_write(STUBS+i*8,b'\xc0\x03\x5f\xd6')
mu.mem_write(VM+8+6*8,struct.pack('<Q',STUBS+6*8))

OBJBASE=0x4000000; mu.mem_map(OBJBASE,0x400000)
tok=[OBJBASE+0x10000]
def newtok():
    p=tok[0]; tok[0]+=0x40; return p

# byte[] buffers
arrays={}   # token -> bytearray
def newarray(sz):
    p=newtok(); arrays[p]=bytearray(sz); return p
streams={}  # input stream token -> {'data':bytes,'pos':int}
outputs={}  # block_index -> bytearray

method_map={}
class_map={}
XREGS=[UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,
       UC_ARM64_REG_X4,UC_ARM64_REG_X5,UC_ARM64_REG_X6,UC_ARM64_REG_X7]

JNI_NAMES={4:'GetVersion',5:'DefineClass',6:'FindClass',7:'FromReflectedMethod',
 14:'ExceptionOccurred',16:'ExceptionDescribe',17:'ExceptionClear',18:'FatalError',
 21:'NewGlobalRef',22:'DeleteGlobalRef',23:'DeleteLocalRef',
 28:'NewObject',31:'GetObjectClass',32:'IsInstanceOf',33:'GetMethodID',
 34:'CallObjectMethod',35:'CallObjectMethodV',36:'CallObjectMethodA',
 37:'CallBooleanMethod',38:'CallBooleanMethodV',39:'CallBooleanMethodA',
 48:'CallIntMethod',49:'CallIntMethodV',60:'CallVoidMethod',61:'CallVoidMethodA',
 113:'GetStaticMethodID',114:'CallStaticObjectMethod',141:'CallStaticVoidMethod',
 167:'NewStringUTF',168:'GetStringUTFLength',169:'GetStringUTFChars',170:'ReleaseStringUTFChars',
 171:'GetArrayLength',172:'NewObjectArray',176:'NewByteArray',
 184:'GetByteArrayElements',192:'ReleaseByteArrayElements',
 200:'GetByteArrayRegion',208:'SetByteArrayRegion',
 215:'RegisterNatives',228:'ExceptionCheck'}

def resolve(a):
    if a in STRS: return STRS[a]
    return cstr(a,120)

# read tracking
guard_pos=[0]
log=[]
def find_bytearray_arg(args, mname):
    # args[2]=methodID, args[3..]=varargs pointer for V variant.
    # For non-V (A/V): env,obj,methodID, then args. Try to locate a byte[] token.
    for a in args[2:]:
        if a in arrays: return a
    # For CallIntMethodV, args[3] points to va_list; scan memory for array token
    va=args[3]
    if va and 0x4000000<=va<0x4400000:
        try:
            vals=struct.unpack('<8Q', bytes(mu.mem_read(va,64)))
            for v in vals:
                if v in arrays: return v
        except: pass
    # fallback: most recently created array
    return (list(arrays.keys())[-1] if arrays else None)

def hook_code(uc,addr,size,ud):
    if addr==LR: uc.emu_stop(); return
    if addr in PLT:
        libc_call(PLT[addr]); uc.reg_write(UC_ARM64_REG_PC,uc.reg_read(UC_ARM64_REG_LR)); return
    if STUBS<=addr<STUBS+0x100000:
        idx=(addr-STUBS)//8
        args=[uc.reg_read(r) for r in XREGS]
        nm=JNI_NAMES.get(idx,f'JNI[{idx}]')
        ret=newtok()
        detail=''
        # exception handling - MUST return 0 (no exception)
        if idx in (14,17,228):
            ret=0; detail=' (no exception)'
        # NewStringUTF: args[1]=C string -> jstring token
        elif idx==167:
            cv=cstr(args[1],200)
            ret=newtok(); detail=f' NewStringUTF {cv[:60]!r}'
        # GetStringUTFChars: args[1]=jstring token -> pointer to chars
        elif idx==169:
            ret=args[1]; detail=' GetStringUTFChars'
        elif idx==170:
            ret=0
        # FindClass
        elif idx==6:
            cn=resolve(args[1]); class_map[args[0]]=cn; detail=f' {cn}'
        # GetMethodID / GetStaticMethodID
        elif idx==33:
            mn=resolve(args[2]); sg=resolve(args[3]); cl=class_map.get(args[1],'?')
            detail=f' {cl}.{mn}{sg}'
            ret=newtok(); method_map[ret]=(cl,mn,sg)
        elif idx==31:
            detail=f' obj={args[1]:#x}'
        # NewByteArray -> real buffer
        elif idx==176:
            sz=args[1]&0xffffffff
            ret=newarray(sz); arrays[ret]=bytearray(sz)
            detail=f' size={sz} -> {ret:#x}'
        # GetByteArrayElements -> return pointer to native buffer with array data
        elif idx==184:
            arr=args[1]
            data=bytes(arrays.get(arr,b''))
            p=hp[0]; hp[0]=(p+len(data)+0x20+15)&~15
            try: mu.mem_write(p,data)
            except: pass
            ret=p
            detail=f' arr={arr:#x} -> {p:#x} ({len(data)}B) head={data[:16].hex()}'
        elif idx==192:
            # ReleaseByteArrayElements: native may have modified buffer; copy back
            arr=args[1]; buf=args[2]
            try:
                data=bytes(mu.mem_read(buf,len(arrays.get(arr,b''))))
                if arr in arrays: arrays[arr]=bytearray(data)
            except: pass
            ret=0; detail=f' arr={arr:#x} <- {buf:#x}'
        # GetArrayLength
        elif idx==171:
            arr=args[1]; ret=len(arrays.get(arr,b'')); detail=f' arr={arr:#x} len={ret}'
        # GetByteArrayRegion(env,arr,start,len,buf)
        elif idx==200:
            arr,start,ln,buf=args[1],args[2]&0xffffffff,args[3]&0xffffffff,args[4]
            a=arrays.get(arr,bytearray())
            data=bytes(a[start:start+ln])
            try: mu.mem_write(buf,data)
            except: pass
            detail=f' arr={arr:#x} [{start}:{start+ln}] -> {buf:#x}'
            ret=0
        # SetByteArrayRegion(env,arr,start,len,buf)
        elif idx==208:
            arr,start,ln,buf=args[1],args[2]&0xffffffff,args[3]&0xffffffff,args[4]
            try: data=bytes(mu.mem_read(buf,ln))
            except: data=b''
            if arr in arrays:
                a=arrays[arr]
                if start+ln<=len(a): a[start:start+ln]=data
                else: arrays[arr]=bytearray(data)
            detail=f' arr={arr:#x} [{start}:{start+ln}] <- {buf:#x} ({ln}B)'
            ret=0
        # NewObject: FileInputStream/FileOutputStream -> associate
        elif idx in (28,29,30):
            cl=class_map.get(args[1],'?'); detail=f' {cl}'
            obj=newtok()
            if 'FileInputStream' in cl or 'FileOutputStream' in cl:
                streams[obj]={'data':bytearray(),'pos':0}
            ret=obj
        # Call*Method - resolve name, implement read/write
        elif idx in (34,35,36,37,38,39,48,49,50,60,61,62,114,115):
            obj=args[1]; mid=args[2]; mm=method_map.get(mid,('?','?','?'))
            cl,mn,sg=mm
            detail=f' {cl}.{mn} obj={obj:#x}'
            # read([B)I -> fill byte[] with guard data
            if mn=='read' and '[' in sg:
                arr=find_bytearray_arg(args,mn)
                if arr is not None and arr in arrays:
                    n=len(arrays[arr]); chunk=guard[guard_pos[0]:guard_pos[0]+n]
                    arrays[arr][:len(chunk)]=chunk
                    guard_pos[0]+=len(chunk)
                    ret=len(chunk)
                    detail+=f' -> read {ret}B (pos {guard_pos[0]}/{len(guard)})'
                else:
                    ret=-1; detail+=' EOF'
            # write([BII)V -> capture
            elif mn=='write':
                # CallVoidMethodA: args = env,obj,methodID, jvalue* array
                # find the byte[] among all arrays - the one just decrypted
                arr=find_bytearray_arg(args,mn)
                if arr is None:
                    arr=(list(arrays.keys())[-1] if arrays else None)
                ln=len(arrays[arr]) if arr in arrays else 0
                if arr in arrays:
                    data=bytes(arrays[arr])
                    # guard_pos was advanced by read; the written block is the previous 8192 bytes
                    blk=(guard_pos[0]-1)//8192
                    outputs[blk]=bytearray(data)
                    detail+=f' WRITE blk={blk} arr={arr:#x} {ln}B head={data[:16].hex()}'
                ret=0
            # exists -> true, mkdirs -> true, delete -> true, isDirectory etc
            elif mn in ('exists','mkdirs','delete','canWrite','setWritable'):
                ret=1
            elif mn in ('getAbsolutePath',):
                p=newtok(); mu.mem_write(p,b'/data/user/0/app/sharedb/config.db\0'); ret=p
            elif mn=='getResourceAsStream':
                st=newtok(); streams[st]={'data':bytearray(guard),'pos':0}; ret=st
                detail+=' -> InputStream(guard)'
            elif 'close' in mn:
                ret=0
            else:
                ret=newtok()
        log.append((nm,detail))
        uc.reg_write(UC_ARM64_REG_X0,ret)
        return

def hook_bad(uc,acc,addr,sz,val,ud):
    print(f'MEMERR acc={acc} addr={addr:#x} pc={uc.reg_read(UC_ARM64_REG_PC):#x}')
    uc.emu_stop()

mu.hook_add(UC_HOOK_CODE,hook_code)
mu.hook_add(UC_HOOK_MEM_INVALID,hook_bad)
mu.reg_write(UC_ARM64_REG_SP,0x1000000+0x200000)
mu.reg_write(UC_ARM64_REG_LR,LR)
mu.reg_write(UC_ARM64_REG_X0,ENV)
mu.reg_write(UC_ARM64_REG_X1,newtok())
mu.reg_write(UC_ARM64_REG_X2,newtok())
print('=== emulate getLoader with real data flow ===')
import time
t0=time.time()
for seg in range(30):
    if guard_pos[0]>=len(guard): break
    pc_before=mu.reg_read(UC_ARM64_REG_PC)
    start_pc = 0x5894 if seg==0 else pc_before
    try:
        mu.emu_start(start_pc, LR, count=80000000)
        pc=mu.reg_read(UC_ARM64_REG_PC)
        print(f'SEG{seg} done pc={pc:#x} guard_pos={guard_pos[0]} time={time.time()-t0:.0f}s')
        if pc==LR: break
    except Exception as ex:
        print('ERR',str(ex)[:160],'pc',hex(mu.reg_read(UC_ARM64_REG_PC)),'guard_pos',guard_pos[0]); break
print('captured blocks:',len(outputs),'max blk',max(outputs) if outputs else -1)
if outputs:
    merged=b''.join(bytes(outputs[i]) for i in sorted(outputs))
    open(OUT,'wb').write(merged)
    print('wrote',OUT,len(merged),'head',merged[:32].hex(' '))
