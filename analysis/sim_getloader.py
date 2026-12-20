import sys, struct, logging, re
logging.disable(logging.CRITICAL)
from unicorn import *
from unicorn.arm64_const import *
from elftools.elf.elffile import ELFFile

SO = r'C:\Users\59792\WorkBuddy\2026-12-19-14-06-42\analysis\assets_wexguard_v8.so'
GUARD = r'C:\Users\59792\WorkBuddy\2026-12-19-14-06-42\analysis\assets_wexshinidie.guard'
raw = open(SO, 'rb').read()
guard = open(GUARD, 'rb').read()

mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)

# ---- map ELF PT_LOAD (vaddr layout) ----
e = ELFFile(open(SO, 'rb'))
for seg in e.iter_segments():
    if seg['p_type'] == 'PT_LOAD':
        va, off, fsz, msz = seg['p_vaddr'], seg['p_offset'], seg['p_filesz'], seg['p_memsz']
        base = va & ~0xFFF
        size = ((va + msz - base) + 0xFFF) & ~0xFFF
        try:
            mu.mem_map(base, size)
        except UcError:
            pass
        mu.mem_write(va, raw[off:off+fsz])
# stack
STACK = 0x700000
mu.mem_map(STACK, 0x200000)
# TLS (tpidr_el0) with stack guard at +0x28
TLS = 0x600000
mu.mem_map(TLS, 0x1000)
mu.mem_write(TLS+0x28, struct.pack('<Q', 0x1122334455667788))
mu.reg_write(UC_ARM64_REG_TPIDR_EL0, TLS)

# ---- libc stubs via PLT ----
PLT = {0xd00:'atoi',0xd10:'__cxa_finalize',0xd20:'time',0xd30:'__stack_chk_fail',
       0xd40:'strftime',0xd50:'strstr',0xd60:'strdup',0xd70:'strlen',
       0xd80:'localtime',0xd90:'malloc',0xda0:'free',0xdb0:'strcpy',0xdc0:'__cxa_atexit'}
HEAP = 0x900000
mu.mem_map(HEAP, 0x100000)
heap_ptr = [HEAP+0x10000]
TM = 0x1200000
mu.mem_map(TM, 0x1000)
def cstr(addr, n=300):
    b = bytes(mu.mem_read(addr, n))
    return b.split(b'\0')[0].decode('latin1','replace')
def libc_call(name):
    R = lambda r: mu.reg_read(r)
    W = lambda r,v: mu.reg_write(r,v)
    X0,X1,X2,X3 = UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3
    if name=='time':
        W(X0, 1766208000); return
    if name=='localtime':
        # fill tm struct
        vals=[0,21,2,20,11,126,0,353,0]  # sec,min,hour,mday,mon,year,wday,yday,isdst
        mu.mem_write(TM, b''.join(struct.pack('<i',v) for v in vals))
        W(X0, TM); return
    if name=='strftime':
        buf=R(X0); mx=R(X1); fmt=cstr(R(X2))
        s='20261220'.encode()[:mx-1]
        mu.mem_write(buf, s+b'\0'); W(X0,len(s)); return
    if name=='strlen':
        W(X0, len(cstr(R(X0)).encode('latin1'))); return
    if name=='malloc':
        sz=R(X0); p=heap_ptr[0]; heap_ptr[0]=(p+sz+0x10+15)&~15; W(X0,p); return
    if name=='free':
        W(X0,0); return
    if name=='strcpy':
        src=cstr(R(X1)).encode('latin1'); mu.mem_write(R(X0), src+b'\0'); W(X0,R(X0)); return
    if name=='strdup':
        src=cstr(R(X0)).encode('latin1'); p=heap_ptr[0]; heap_ptr[0]+=len(src)+0x10
        mu.mem_write(p,src+b'\0'); W(X0,p); return
    if name=='atoi':
        try: W(X0,int(cstr(R(X0))))
        except: W(X0,0)
        return
    if name=='strstr':
        W(X0,0); return
    if name=='__stack_chk_fail':
        print('!! stack_chk_fail'); return
    if name in ('__cxa_finalize','__cxa_atexit'):
        W(X0,0); return
    W(X0,0)

# ---- JNIEnv fake ----
ENV = 0x1300000; STUBS = 0x1400000; VM = 0x1500000
mu.mem_map(ENV,0x10000); mu.mem_map(STUBS,0x20000); mu.mem_map(VM,0x1000)
mu.mem_write(ENV, struct.pack('<Q', ENV+8))       # env->functions
mu.mem_write(VM, struct.pack('<Q', VM+8))
for i in range(600):
    mu.mem_write(ENV+8+i*8, struct.pack('<Q', STUBS+i*8))
    mu.mem_write(STUBS+i*8, b'\xc0\x03\x5f\xd6')  # ret
# JavaVM GetEnv at index 6
mu.mem_write(VM+8+6*8, struct.pack('<Q', STUBS+6*8))

FAKE_LR = 0x7ffffff0
calls=[]
reg_natives=[]
def hook_code(uc, addr, size, ud):
    if addr == FAKE_LR:
        uc.emu_stop(); return
    if addr in PLT:
        # simulate libc and skip instruction by jumping to LR
        libc_call(PLT[addr])
        lr = uc.reg_read(UC_ARM64_REG_LR)
        uc.reg_write(UC_ARM64_REG_PC, lr)
        return
    if STUBS <= addr < STUBS+0x20000:
        idx = (addr-STUBS)//8
        args = [uc.reg_read(r) for r in (UC_ARM64_REG_X0,UC_ARM64_REG_X1,UC_ARM64_REG_X2,UC_ARM64_REG_X3,UC_ARM64_REG_X4,UC_ARM64_REG_X5)]
        calls.append((idx,args))
        if len(calls) <= 120:
            extra=''
            if 2 <= idx <= 4 or idx in (25,):
                extra=' name='+repr(cstr(args[2] if idx<25 else args[2],80))+' sig='+repr(cstr(args[3] if idx<25 else args[3],80))
            print(f'JNI[{idx:3d}] a0={args[0]:#x} a1={args[1]:#x} a2={args[2]:#x} a3={args[3]:#x}{extra}')
        # default return
        uc.reg_write(UC_ARM64_REG_X0, 0x1700000+idx*0x40)
        return

def hook_bad(uc, acc, addr, size, val, ud):
    print(f'MEMERR acc={acc} addr={addr:#x} size={size} val={val:#x} pc={uc.reg_read(UC_ARM64_REG_PC):#x}')
    uc.emu_stop()

mu.hook_add(UC_HOOK_CODE, hook_code)
mu.hook_add(UC_HOOK_MEM_INVALID, hook_bad)

# ---- step 1: run datadiv decode to restore strings ----
mu.reg_write(UC_ARM64_REG_LR, FAKE_LR)
try:
    mu.emu_start(0x1a44, FAKE_LR, count=3000000)
except Exception as ex:
    print('decode ERR', str(ex)[:150], 'pc', hex(mu.reg_read(UC_ARM64_REG_PC)))
data = bytes(mu.mem_read(0xc000, 0x5a7))
ss = [s.decode('latin1') for s in re.findall(rb'[ -~]{3,}', data)]
print('decoded strings:', len(ss), ss[:8])

# ---- step 2: emulate getLoader ----
calls.clear()
mu.reg_write(UC_ARM64_REG_SP, STACK+0x100000)
mu.reg_write(UC_ARM64_REG_LR, FAKE_LR)
# x0=JNIEnv, x1=fake class, x2=fake context obj
mu.reg_write(UC_ARM64_REG_X0, ENV)
mu.mem_map(0x1600000,0x1000)
mu.reg_write(UC_ARM64_REG_X1, 0x1600000)
mu.reg_write(UC_ARM64_REG_X2, 0x1600100)
print('\n=== emulate getLoader @0x5894 ===')
try:
    mu.emu_start(0x5894, FAKE_LR, count=8000000)
    print('done, pc', hex(mu.reg_read(UC_ARM64_REG_PC)))
except Exception as ex:
    print('getLoader ERR', str(ex)[:200], 'pc', hex(mu.reg_read(UC_ARM64_REG_PC)))
print('total JNI calls', len(calls))
