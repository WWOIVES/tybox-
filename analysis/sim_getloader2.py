import sys, struct, logging, re
logging.disable(logging.CRITICAL)
from unicorn import *
from unicorn.arm64_const import *
from elftools.elf.elffile import ELFFile

SO = r'C:\Users\59792\WorkBuddy\2026-12-19-14-06-42\analysis\assets_wexguard_v8.so'
GUARD = r'C:\Users\59792\WorkBuddy\2026-12-19-14-06-42\analysis\assets_wexshinidie.guard'
raw = open(SO, 'rb').read()
guard = open(GUARD, 'rb').read()

# ============ STEP 1: 干净实例跑 datadiv decode ============
mu0 = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
mu0.mem_map(0, 0x10000)
mu0.mem_write(0, raw[:0x10000])
STACK0 = 0x200000
mu0.mem_map(STACK0, 0x10000)
mu0.reg_write(UC_ARM64_REG_SP, STACK0+0x8000)
LR = 0x7ffffff0
mu0.reg_write(UC_ARM64_REG_LR, LR)
mu0.reg_write(UC_ARM64_REG_X0, 0)
# .data 内容放到 vaddr c000 (file off b000)
mu0.mem_write(0xc000, raw[0xb000:0xb000+0x5a7])
try:
    mu0.emu_start(0x1a44, LR, count=3000000)
except Exception as ex:
    print('decode ERR', str(ex)[:120])
decoded_data = bytes(mu0.mem_read(0xc000, 0x5a7))
open(r'C:\Users\59792\WorkBuddy\2026-12-19-14-06-42\analysis\data_decoded_final.bin','wb').write(decoded_data)
# 建立字符串表: addr -> string
STRS={}
for m in re.finditer(rb'[ -~]{3,}', decoded_data):
    STRS[0xc000+m.start()] = m.group().decode('latin1')
print('decoded strings', len(STRS))
for a,s in sorted(STRS.items())[:50]:
    print(f'  {a:#x} {s}')

# ============ STEP 2: 主模拟实例 ============
mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
e = ELFFile(open(SO,'rb'))
for seg in e.iter_segments():
    if seg['p_type']=='PT_LOAD':
        va,off,fsz,msz=seg['p_vaddr'],seg['p_offset'],seg['p_filesz'],seg['p_memsz']
        base=va&~0xFFF; size=((va+msz-base)+0xFFF)&~0xFFF
        try: mu.mem_map(base,size)
        except: pass
        mu.mem_write(va,raw[off:off+fsz])
# 覆盖为已解码的 .data
mu.mem_write(0xc000, decoded_data)
STACK=0x700000; mu.mem_map(STACK,0x200000)
TLS=0x600000; mu.mem_map(TLS,0x1000)
mu.mem_write(TLS+0x28,struct.pack('<Q',0x1122334455667788))
mu.reg_write(UC_ARM64_REG_TPIDR_EL0,TLS)

def cstr(addr,n=200):
    if addr==0 or not (0<=addr<0x2000000 or 0x6000000<=addr<0x1c00000): return ''
    try: b=bytes(mu.mem_read(addr,n))
    except: return ''
    return b.split(b'\0')[0].decode('latin1','replace')

# libc
PLT={0xd00:'atoi',0xd10:'cxa_fin',0xd20:'time',0xd30:'chkfail',0xd40:'strftime',
     0xd50:'strstr',0xd60:'strdup',0xd70:'strlen',0xd80:'localtime',0xd90:'malloc',
     0xda0:'free',0xdb0:'strcpy',0xdc0:'cxa_atexit'}
HEAP=0x900000; mu.mem_map(HEAP,0x200000); hp=[HEAP+0x10000]
TM=0x1200000; mu.mem_map(TM,0x1000)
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
        sz=R(X0); p=hp[0]; hp[0]=(p+sz+0x10+15)&~15; W(X0,p)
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

# JNIEnv
ENV=0x1300000; STUBS=0x1400000; VM=0x1600000
mu.mem_map(ENV,0x10000); mu.mem_map(STUBS,0x100000); mu.mem_map(VM,0x1000)
mu.mem_write(ENV,struct.pack('<Q',ENV+8))
mu.mem_write(VM,struct.pack('<Q',VM+8))
for i in range(600):
    mu.mem_write(ENV+8+i*8,struct.pack('<Q',STUBS+i*8))
    mu.mem_write(STUBS+i*8,b'\xc0\x03\x5f\xd6')
mu.mem_write(VM+8+6*8,struct.pack('<Q',STUBS+6*8))

# fake objects/classes
OBJBASE=0x1a00000; mu.mem_map(OBJBASE,0x200000)
tok=[OBJBASE+0x10000]
def newtok(tag=''):
    p=tok[0]; tok[0]+=0x100; return p
method_map={}   # methodID -> (cls,name,sig)
class_map={}    # classPtr -> name
calls=[]
def resolve(addr):
    if addr in STRS: return STRS[addr]
    return cstr(addr,120)

JNI_NAMES={6:'FindClass',33:'GetMethodID',31:'GetObjectClass',32:'IsInstanceOf',
 34:'CallObjectMethod',35:'CallObjectMethodV',36:'CallObjectMethodA',
 37:'CallBooleanMethod',38:'CallBooleanMethodV',39:'CallBooleanMethodA',
 48:'CallIntMethod',49:'CallIntMethodV',50:'CallIntMethodA',
 60:'CallVoidMethod',61:'CallVoidMethodV',62:'CallVoidMethodA',
 28:'NewObject',29:'NewObjectV',30:'NewObjectA',
 113:'GetStaticMethodID',114:'CallStaticObjectMethod',
 176:'NewByteArray',184:'SetByteArrayRegion',167:'GetByteArrayRegion',
 228:'GetArrayLength',37:'CallBooleanMethod',114:'CallStaticObjectMethod'}

def hook_code(uc,addr,size,ud):
    if addr==LR: uc.emu_stop(); return
    if addr in PLT:
        libc_call(PLT[addr])
        uc.reg_write(UC_ARM64_REG_PC, uc.reg_read(UC_ARM64_REG_LR)); return
    if STUBS<=addr<STUBS+0x100000:
        idx=(addr-STUBS)//8
        XREGS=[UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,UC_ARM64_REG_X4,UC_ARM64_REG_X5,UC_ARM64_REG_X6,UC_ARM64_REG_X7]
        args=[uc.reg_read(r) for r in XREGS]
        nm=JNI_NAMES.get(idx,f'JNI[{idx}]')
        detail=''
        if idx==6:
            cn=resolve(args[1]); class_map[args[0]&0xffffffffff]=cn
            detail=f' class={cn!r}'
            ret=newtok('cls')
        elif idx==33:  # GetMethodID(env,clazz,name,sig)
            method_map[0]=None
            mn=resolve(args[2]); sg=resolve(args[3]); cl=class_map.get(args[1]&0xffffffffff,'?')
            detail=f' {cl}.{mn} {sg!r}'
            ret=newtok('meth')
            method_map[ret]=(cl,mn,sg)
        elif idx==31:
            detail=' obj=%#x'%args[1]; ret=newtok('cls')
        elif idx in (34,35,36,37,38,39,48,49,50,60,61,62,114,28,29,30):
            mid=args[2] if idx not in (28,29,30,114) else args[2]
            mm=method_map.get(mid)
            detail=' method='+repr(mm) if mm else ''
            ret=newtok('obj')
        elif idx==176:
            detail=' size=%d'%args[1]; ret=newtok('arr')
        else:
            ret=newtok('x')
        if len(calls)<200:
            print(f'{nm:22s}{detail}')
        calls.append((idx,args,nm,detail))
        uc.reg_write(UC_ARM64_REG_X0,ret)
        return

def hook_bad(uc,acc,addr,sz,val,ud):
    print(f'MEMERR acc={acc} addr={addr:#x} pc={uc.reg_read(UC_ARM64_REG_PC):#x}')
    uc.emu_stop()

mu.hook_add(UC_HOOK_CODE,hook_code)
mu.hook_add(UC_HOOK_MEM_INVALID,hook_bad)
mu.reg_write(UC_ARM64_REG_SP,STACK+0x100000)
mu.reg_write(UC_ARM64_REG_LR,LR)
mu.reg_write(UC_ARM64_REG_X0,ENV)
mu.reg_write(UC_ARM64_REG_X1,newtok('ctx'))
mu.reg_write(UC_ARM64_REG_X2,newtok('ctx2'))
print('\n=== emulate getLoader ===')
try:
    mu.emu_start(0x5894,LR,count=10000000)
    print('done pc',hex(mu.reg_read(UC_ARM64_REG_PC)))
except Exception as ex:
    print('ERR',str(ex)[:160],'pc',hex(mu.reg_read(UC_ARM64_REG_PC)))
print('total',len(calls))
