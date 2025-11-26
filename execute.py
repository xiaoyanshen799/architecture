#! python
# (c) DL, UTA, 2009 - 2016
# Extended with hazard detection (scoreboard), 1-bit branch predictor,
# and a simple L1 cache simulator (configurable unified or split I/D)
import  sys, string, time
wordsize = 24                                        # everything is a word
numregbits = 3                                       # actually +1, msb is indirect bit
opcodesize = 5
addrsize = wordsize - (opcodesize+numregbits+1)      # num bits in address
memloadsize = 1024                                   # change this for larger programs
numregs = 2**numregbits
regmask = (numregs*2)-1                              # including indirect bit
addmask = (2**(wordsize - addrsize)) -1
nummask = (2**(wordsize))-1
opcposition = wordsize - (opcodesize + 1)            # shift value to position opcode
reg1position = opcposition - (numregbits +1)            # first register position
reg2position = reg1position - (numregbits +1)
memaddrimmedposition = reg2position                  # mem address or immediate same place as reg2
realmemsize = memloadsize * 1                        # this is memory size, should be (much) bigger than a program
#memory management regs
codeseg = numregs - 1                                # last reg is a code segment pointer
dataseg = numregs - 2                                # next to last reg is a data segment pointer
#ints and traps
trapreglink = numregs - 3                            # store return value here
trapval     = numregs - 4                            # pass which trap/int
mem = [0] * realmemsize                              # this is memory, init to 0 
reg = [0] * numregs                                  # registers
clock = 1                                            # clock starts ticking
ic = 0                                               # instruction count
numcoderefs = 0                                      # number of times instructions read
numdatarefs = 0                                      # number of times data read
starttime = time.time()
curtime = starttime

# ---------------- Output controls, hazards and prediction ----------------
# Printing controls (default: silent unless enabled)
quiet = 0                         # master switch: suppress prints if 1
trap_dump = 0                     # dump regs/mem/time on trap 0/1
hazards_enabled = 0               # compute and report hazards if 1
hazard_verbose  = 0               # per-instruction hazard lines if 1
hazard_summary  = 0               # summary at end if 1
branch_mispred_penalty = 2        # 5-stage, resolve in EX -> flush IF/ID

# scoreboard: earliest cycle when each register's value is available for a consumer in ID
sb_ready = [0] * numregs
pipe_cycle = 0                    # next issue (IF) cycle for the next instruction

# 1-bit predictor: pc -> 0 (not taken) or 1 (taken)
bp_table = {}

# Per-instruction hazard trace for summary
hazard_trace = []

def reg_index(r):
    # strip indirect bit to get physical register index
    if ( (r & (1<<numregbits)) == 0 ):
        return r
    else:
        return (r - (1<<numregbits))

def compute_reads_writes(opc, r1, r2):
    # returns (reads, writes) sets of register indices
    reads = []
    writes = []
    # map opcodes to mnemonics using table defined later
    if opcodes.has_key(opc):
        instype, mnem = opcodes[opc]
    else:
        return (reads, writes)
    # Determine reads/writes based on instruction semantics (registers only)
    if mnem == 'add' or mnem == 'sub':
        reads.append(reg_index(r1))
        reads.append(reg_index(r2))
        writes.append(reg_index(r1))
    elif mnem == 'dec' or mnem == 'inc':
        reads.append(reg_index(r1))
        writes.append(reg_index(r1))
    elif mnem == 'ld':
        # load into r1; no reg reads for address (immediate)
        writes.append(reg_index(r1))
    elif mnem == 'st':
        # store value from r1
        reads.append(reg_index(r1))
    elif mnem == 'ldi':
        # immediate to r1
        writes.append(reg_index(r1))
    elif mnem == 'bnz':
        reads.append(reg_index(r1))
    elif mnem == 'brl':
        writes.append(reg_index(r1))
    elif mnem == 'ret':
        reads.append(reg_index(r1))
    elif mnem == 'int':
        writes.append(reg_index(r1))
    elif mnem == 'vadd':
        reads.append(reg_index(r1))
        reads.append(reg_index(r2))
    elif mnem == 'vsum':
        reads.append(reg_index(r2))
        writes.append(reg_index(r1))
    return (reads, writes)

def hazard_issue(pc, opc, r1, r2, outcome_known, branch_taken):
    # Compute data stalls and control stalls, update scoreboard and bp
    global pipe_cycle, sb_ready, bp_table
    reads, writes = compute_reads_writes(opc, r1, r2)
    # data hazard: sources must be ready by ID stage (issue+1)
    data_stall = 0
    for s in reads:
        needed = sb_ready[s]
        id_cycle = pipe_cycle + 1
        if needed > id_cycle:
            data_stall = max(data_stall, needed - id_cycle)
    real_issue = pipe_cycle + data_stall
    # control hazard: only for conditional branch
    control_stall = 0
    pred_before = None
    pred_after = None
    if opcodes.has_key(opc) and opcodes[opc][1] == 'bnz' and outcome_known:
        pred_before = bp_table.get(pc, 0)
        if pred_before != (1 if branch_taken else 0):
            control_stall = branch_mispred_penalty
        # update predictor
        bp_table[pc] = 1 if branch_taken else 0
        pred_after = bp_table[pc]
    # update scoreboard for writes: value available at WB (issue+4)
    for d in writes:
        sb_ready[d] = real_issue + 4
    # advance pipe for next instruction
    pipe_cycle = real_issue + 1 + control_stall
    return (reads, writes, data_stall, control_stall, real_issue, pred_before, pred_after)
def startexechere ( p ):
    # start execution at this address
    reg[ codeseg ] = p    
def loadmem():                                       # get binary load image
  curaddr = 0
  for line in open("a.out", 'r').readlines():
    token = string.split( string.lower( line ))      # first token on each line is mem word, ignore rest
    if ( token[ 0 ] == 'go' ):
        startexechere(  int( token[ 1 ] ) )
    else:    
        mem[ curaddr ] = int( token[ 0 ], 0 )                
        curaddr = curaddr = curaddr + 1
def getcodemem ( a ):
    # get code memory at this address (with I-cache if enabled)
    addr = a + reg[ codeseg ]
    if cache_enabled:
        return cache_read('I', addr)
    else:
        return mem[ addr ]
def getdatamem ( a ):
    # get data memory at this address (with D-cache if enabled)
    addr = a + reg[ dataseg ]
    if cache_enabled:
        return cache_read('D', addr)
    else:
        return mem[ addr ]
def getregval ( r ):
    # get reg or indirect value
    if ( (r & (1<<numregbits)) == 0 ):               # not indirect
       rval = reg[ r ] 
    else:
       rval = getdatamem( reg[ r - numregs ] )       # indirect data with mem address
    return ( rval )
def checkres( v1, v2, res):
    v1sign = ( v1 >> (wordsize - 1) ) & 1
    v2sign = ( v2 >> (wordsize - 1) ) & 1
    ressign = ( res >> (wordsize - 1) ) & 1
    if ( ( v1sign ) & ( v2sign ) & ( not ressign ) ):
      return ( 1 )
    elif ( ( not v1sign ) & ( not v2sign ) & ( ressign ) ):
      return ( 1 )
    else:
      return( 0 )
def dumpstate ( d ):
    if ( d == 1 ):
        if not quiet:
            print reg
    elif ( d == 2 ):
        if not quiet:
            print mem
    elif ( d == 3 ):
        if not quiet:
            print 'clock=', clock, 'IC=', ic, 'Coderefs=', numcoderefs,'Datarefs=', numdatarefs, 'Start Time=', starttime, 'Currently=', time.time() 
def trap ( t ):
    # unusual cases
    # trap 0 illegal instruction
    # trap 1 arithmetic overflow
    # trap 2 sys call
    # trap 3+ user
    rl = trapreglink                            # store return value here
    rv = trapval
    if ( ( t == 0 ) | ( t == 1 ) ):
       if trap_dump:
           dumpstate( 1 )
           dumpstate( 2 )
           dumpstate( 3 )
    elif ( t == 2 ):                          # sys call, reg trapval has a parameter
       what = reg[ trapval ] 
       if ( what == 1 ):
           a = a        #elapsed time
    return ( -1, -1 )
    return ( rv, rl )
# opcode type (1 reg, 2 reg, reg+addr, immed), mnemonic  
opcodes = { 1: (2, 'add'), 2: ( 2, 'sub'), 
            3: (1, 'dec'), 4: ( 1, 'inc' ),
            7: (3, 'ld'),  8: (3, 'st'), 9: (3, 'ldi'),
           12: (3, 'bnz'), 13: (3, 'brl'),
            14: (1, 'ret'),
            16: (3, 'int'),
            17: (5, 'vadd'), 18: (5, 'vsum') }

# ---------------- L1 Cache (Direct-Mapped) ----------------
# Config knobs
cache_enabled = 1
cache_mode = 'dm-unified'     # 'dm-unified' or 'split'
# unified L1 default: 2 words/line, 4 lines
u_line_words = 2
u_num_lines  = 4
# split L1 default: keep total capacity equal to unified by halving lines
# i.e., if unified is (B, N), split uses (B, N/2) for I and D each.
s_line_words_i = u_line_words
s_num_lines_i  = max(1, u_num_lines // 2)
s_line_words_d = u_line_words
s_num_lines_d  = max(1, u_num_lines // 2)

# Latencies (cycles)
L1_CYC = 1
L2_CYC = 4
MEM_CYC = 25
use_L2 = 1                  # if 1: L1 miss cost = L2_CYC; if 0: cost = MEM_CYC
write_back = 1              # write-back, write-allocate
write_allocate = 1
cache_report = 0            # print cache stats at end if 1
cache_dump   = 0            # dump cache contents at end if 1

# Perf counters
i_refs = 0
i_hits = 0
d_refs = 0
d_hits = 0
mem_cycles = 0

class CacheDM(object):
    def __init__(self, line_words, num_lines, name):
        self.line_words = line_words
        self.num_lines = num_lines
        self.name = name
        self.valid = [0] * num_lines
        self.tag   = [0] * num_lines
        self.dirty = [0] * num_lines
        self.data  = [[0]*line_words for _ in range(num_lines)]
        self.hits  = 0
        self.misses= 0
        self.access= 0

    def _index(self, addr):
        block = addr // self.line_words
        index = block % self.num_lines
        tag   = block // self.num_lines
        offset= addr % self.line_words
        base  = block * self.line_words
        return index, tag, offset, base

    def _flush_line(self, index):
        # write-back dirty line to memory (no L2 modeling, charge flat cost)
        global mem_cycles
        if self.valid[index] and self.dirty[index]:
            # write back entire block
            base_block = (self.tag[index] * self.num_lines + index) * self.line_words
            for i in range(self.line_words):
                mem[ base_block + i ] = self.data[index][i]
            mem_cycles += (L2_CYC if use_L2 else MEM_CYC)
            self.dirty[index] = 0

    def _fill_line(self, addr):
        # bring block from memory
        global mem_cycles
        index, tag, offset, base = self._index(addr)
        # evict if needed
        self._flush_line(index)
        # fetch from lower level
        for i in range(self.line_words):
            self.data[index][i] = mem[ base + i ]
        self.valid[index] = 1
        self.tag[index] = tag
        self.dirty[index] = 0
        mem_cycles += (L2_CYC if use_L2 else MEM_CYC)
        return index, offset

    def read(self, addr):
        # returns (val, hit)
        global mem_cycles
        self.access += 1
        index, tag, offset, base = self._index(addr)
        hit = (self.valid[index] and (self.tag[index] == tag))
        if hit:
            self.hits += 1
            mem_cycles += L1_CYC
            return self.data[index][offset], 1
        else:
            self.misses += 1
            # fill
            index, offset = self._fill_line(addr)
            mem_cycles += L1_CYC   # access through L1 after fill
            return self.data[index][offset], 0

    def write(self, addr, val):
        # returns hit (1/0)
        global mem_cycles
        self.access += 1
        index, tag, offset, base = self._index(addr)
        hit = (self.valid[index] and (self.tag[index] == tag))
        if not hit:
            self.misses += 1
            if write_allocate:
                index, offset = self._fill_line(addr)
            else:
                # write-no-allocate: write directly to memory; charge lower-level cost
                mem[ addr ] = val
                mem_cycles += (MEM_CYC if not use_L2 else L2_CYC)
                mem_cycles += L1_CYC
                return 0
        else:
            self.hits += 1
        # write into cache line
        self.data[index][offset] = val
        if write_back:
            self.dirty[index] = 1
            # only L1 hit cost
            mem_cycles += L1_CYC
        else:
            # write-through: also update memory now
            mem[ addr ] = val
            mem_cycles += L1_CYC + (L2_CYC if use_L2 else MEM_CYC)
        return 1 if hit else 0

    def dump(self):
        # Return a list of (index, valid, tag, base_addr, words[])
        out = []
        for i in range(self.num_lines):
            blocknum = self.tag[i] * self.num_lines + i
            base_addr = blocknum * self.line_words
            out.append((i, self.valid[i], self.tag[i], base_addr, list(self.data[i])))
        return out

def init_caches():
    global L1U, L1I, L1D
    L1U = None
    L1I = None
    L1D = None
    if cache_enabled:
        if cache_mode == 'dm-unified':
            L1U = CacheDM(u_line_words, u_num_lines, 'L1U')
        else:
            L1I = CacheDM(s_line_words_i, s_num_lines_i, 'L1I')
            L1D = CacheDM(s_line_words_d, s_num_lines_d, 'L1D')

def apply_cache_args():
    # Optional CLI to set cache params quickly
    global cache_mode, u_line_words, u_num_lines
    global s_line_words_i, s_num_lines_i, s_line_words_d, s_num_lines_d
    global use_L2, write_back
    global quiet, hazards_enabled, hazard_verbose, hazard_summary, trap_dump
    global cache_report, cache_dump
    args = sys.argv[1:]
    for a in args:
        if a.startswith('--cache='):
            v = a.split('=',1)[1]
            if v in ('dm','dm-unified','unified'):
                cache_mode = 'dm-unified'
            elif v in ('split','sp'):
                cache_mode = 'split'
        elif a.startswith('--words='):
            u_line_words = int(a.split('=',1)[1])
        elif a.startswith('--lines='):
            u_num_lines = int(a.split('=',1)[1])
        elif a.startswith('--i-words='):
            s_line_words_i = int(a.split('=',1)[1])
        elif a.startswith('--i-lines='):
            s_num_lines_i = int(a.split('=',1)[1])
        elif a.startswith('--d-words='):
            s_line_words_d = int(a.split('=',1)[1])
        elif a.startswith('--d-lines='):
            s_num_lines_d = int(a.split('=',1)[1])
        elif a.startswith('--use-l2='):
            use_L2 = int(a.split('=',1)[1])
        elif a.startswith('--wb='):
            write_back = int(a.split('=',1)[1])
        elif a.startswith('--quiet='):
            quiet = int(a.split('=',1)[1])
        elif a.startswith('--hazards='):
            hazards_enabled = int(a.split('=',1)[1])
        elif a.startswith('--hz-verbose='):
            hazard_verbose = int(a.split('=',1)[1])
        elif a.startswith('--hz-summary='):
            hazard_summary = int(a.split('=',1)[1])
        elif a.startswith('--trap-dump='):
            trap_dump = int(a.split('=',1)[1])
        elif a.startswith('--cache-report='):
            cache_report = int(a.split('=',1)[1])
        elif a.startswith('--cache-dump='):
            cache_dump = int(a.split('=',1)[1])

def cache_read(kind, addr):
    # kind: 'I' or 'D'
    global i_refs, i_hits, d_refs, d_hits
    if not cache_enabled:
        # direct memory read cost
        global mem_cycles
        mem_cycles += MEM_CYC
        return mem[addr]
    if cache_mode == 'dm-unified':
        if kind == 'I':
            i_refs += 1
        else:
            d_refs += 1
        val, hit = L1U.read(addr)
        if kind == 'I':
            i_hits += hit
        else:
            d_hits += hit
        return val
    else:
        if kind == 'I':
            i_refs += 1
            val, hit = L1I.read(addr)
            i_hits += hit
            return val
        else:
            d_refs += 1
            val, hit = L1D.read(addr)
            d_hits += hit
            return val

def cache_write(addr, val):
    # data write only
    global d_refs, d_hits
    if not cache_enabled:
        global mem_cycles
        mem[addr] = val
        mem_cycles += MEM_CYC
        return
    if cache_mode == 'dm-unified':
        d_refs += 1
        hit = L1U.write(addr, val)
        d_hits += hit
    else:
        d_refs += 1
        hit = L1D.write(addr, val)
        d_hits += hit

def dump_cache_state():
    if (not cache_enabled) or quiet:
        return
    if cache_mode == 'dm-unified':
        print '--- L1 Unified (DM) contents: %d lines, %d words/line ---' % (u_num_lines, u_line_words)
        for (i, v, t, base, words) in L1U.dump():
            print 'idx=%d valid=%d tag=%d base=%d words=%s' % (i, v, t, base, str(words))
    else:
        print '--- L1 Split I/D (DM) contents ---'
        print 'I-Cache: %d lines, %d words/line' % (s_num_lines_i, s_line_words_i)
        for (i, v, t, base, words) in L1I.dump():
            print 'I idx=%d valid=%d tag=%d base=%d words=%s' % (i, v, t, base, str(words))
        print 'D-Cache: %d lines, %d words/line' % (s_num_lines_d, s_line_words_d)
        for (i, v, t, base, words) in L1D.dump():
            print 'D idx=%d valid=%d tag=%d base=%d words=%s' % (i, v, t, base, str(words))

def print_cache_stats():
    total_refs = i_refs + d_refs
    ih = (float(i_hits)/i_refs) if i_refs>0 else 0.0
    dh = (float(d_hits)/d_refs) if d_refs>0 else 0.0
    th = (float(i_hits + d_hits)/total_refs) if total_refs>0 else 0.0
    if quiet:
        return
    print '--- Cache Stats ---'
    if cache_mode == 'dm-unified':
        print 'Mode: Unified DM  lines=%d  words/line=%d' % (u_num_lines, u_line_words)
    else:
        print 'Mode: Split I/D DM  I:(lines=%d, words/line=%d)  D:(lines=%d, words/line=%d)' % \
              (s_num_lines_i, s_line_words_i, s_num_lines_d, s_line_words_d)
    print 'I-refs=%d  I-hits=%d  I-hit-rate=%.2f' % (i_refs, i_hits, ih)
    print 'D-refs=%d  D-hits=%d  D-hit-rate=%.2f' % (d_refs, d_hits, dh)
    print 'Total-refs=%d  Total-hit-rate=%.2f' % (total_refs, th)
    print 'Perf (cycles): %d (L1=%d, L2=%d, MEM=%d, L2-enabled=%d, WB=%d)' % \
          (mem_cycles, L1_CYC, L2_CYC, MEM_CYC, use_L2, write_back)
apply_cache_args()
startexechere( 0 )                                  # start execution here if no "go"
loadmem()                                           # load binary executable
init_caches()
ip = 0                                              # start execution at codeseg location 0
# while instruction is not halt
while( 1 ):
   # instruction fetch (through getcodemem -> I-cache if enabled)
   ir = getcodemem( ip )
   ip = ip + 1
   opcode = ir >> opcposition                       # - decode
   reg1   = (ir >> reg1position) & regmask
   reg2   = (ir >> reg2position) & regmask
   addr   = (ir) & addmask
   ic = ic + 1
   pc     = ip - 1
   instype = opcodes[opcode][0] if opcodes.has_key(opcode) else -1
   mnem    = opcodes[opcode][1] if opcodes.has_key(opcode) else '???'
                                                    # - operand fetch
   if not (opcodes.has_key( opcode )):
      tval, treg = trap(0) 
      if (tval == -1):                              # illegal instruction
         break
   memdata = 0                                      #     contents of memory for loads
   operand1 = 0
   operand2 = 0
   immediate = addr
   inst_type = opcodes[ opcode ][0]
   if inst_type == 1:                               #     dec, inc, ret type
      operand1 = getregval( reg1 )                  #       fetch operands
   elif inst_type == 2:                             #     add, sub type
      operand1 = getregval( reg1 )                  #       fetch operands
      operand2 = getregval( reg2 )
   elif inst_type == 3:                             #     ld, st, br type
      operand1 = getregval( reg1 )                  #       fetch operands
      operand2 = addr                     
   elif inst_type == 0:                             #     ? type
      break
   elif inst_type == 5:                             #     2 reg + immed
      operand1 = getregval( reg1 )
      operand2 = getregval( reg2 )
   if (opcode == 7):                                # get data memory for loads
      memdata = getdatamem( operand2 )
   # execute
   if opcode == 1:                     # add
      result = (operand1 + operand2) & nummask
      if ( checkres( operand1, operand2, result )):
         tval, treg = trap(1) 
         if (tval == -1):                           # overflow
            break
   elif opcode == 2:                   # sub
      result = (operand1 - operand2) & nummask
      if ( checkres( operand1, operand2, result )):
         tval, treg = trap(1) 
         if (tval == -1):                           # overflow
            break
   elif opcode == 3:                   # dec
      result = operand1 - 1
   elif opcode == 4:                   # inc
      result = operand1 + 1
   elif opcode == 7:                   # load
      result = memdata
   elif opcode == 8:                   # store
      # write operand1 to memory at operand2
      daddr = operand2 + reg[ dataseg ]
      if cache_enabled:
          cache_write(daddr, operand1)
      else:
          mem[ daddr ] = operand1
      # no register writeback for store
      result = operand1
   elif opcode == 9:                   # load immediate
      result = operand2
   elif opcode == 12:                  # conditional branch
      result = operand1
      if result <> 0:
         ip = operand2
   elif opcode == 13:                  # branch and link
      result = ip
      ip = operand2
   elif opcode == 14:                   # return
      ip = operand1
   elif opcode == 16:                   # interrupt/sys call
      result = ip
      tval, treg = trap(reg1)
      if (tval == -1):
        break
      reg1 = treg
      ip = operand2
   elif opcode == 17:                  # vector add
      base_dest = operand1
      base_src  = operand2
      count = immediate & addmask
      if count < 0:
         count = 0
      if count > 31:
         count = 31
      ds_base = reg[ dataseg ]
      for i in range(count):
         dest_idx = base_dest + i
         src_idx  = base_src + i
         if (dest_idx + ds_base) >= realmemsize:
            break
         if (src_idx + ds_base) >= realmemsize:
            break
         aval = getdatamem( dest_idx )
         bval = getdatamem( src_idx )
         sumval = (aval + bval) & nummask
         daddr = dest_idx + ds_base
         if cache_enabled:
            cache_write( daddr, sumval )
         else:
            mem[ daddr ] = sumval
      result = operand1
   elif opcode == 18:                  # vector sum
      base_src = operand2
      count = immediate & addmask
      if count < 0:
         count = 0
      if count > 31:
         count = 31
      ds_base = reg[ dataseg ]
      total = 0
      for i in range(count):
         src_idx = base_src + i
         if (src_idx + ds_base) >= realmemsize:
            break
         total = ( total + getdatamem( src_idx ) ) & nummask
      result = total
   # write back
   if ( (opcode == 1) | (opcode == 2 ) | 
         (opcode == 3) | (opcode == 4 ) ):     # arithmetic
        reg[ reg1 ] = result
   elif ( (opcode == 7) | (opcode == 9 )):     # loads
        reg[ reg1 ] = result
   elif (opcode == 13):                        # store return address
        reg[ reg1 ] = result
   elif (opcode == 16):                        # store return address
        reg[ reg1 ] = result
   elif (opcode == 18):                        # store vector sum
        reg[ reg1 ] = result
   # Hazard bookkeeping (after we know branch outcome for bnz)
   if hazards_enabled:
       # Determine branch outcome for bnz
       outcome_known = 1
       branch_taken = 0
       if mnem == 'bnz':
           branch_taken = 1 if (result <> 0) else 0
       # Snapshot scoreboard before issuing (for reporting)
       sb_before = list(sb_ready)
       reads, writes = compute_reads_writes(opcode, reg1, reg2)
        # recompute stalls using the scoreboard BEFORE updates (copy from sb_before)
       # Calculate data stall
       data_stall = 0
       id_cycle = pipe_cycle + 1
       for s in reads:
           needed = sb_before[s]
           if needed > id_cycle:
               data_stall = max(data_stall, needed - id_cycle)
       real_issue = pipe_cycle + data_stall
       # Control stall and predictor updates
       control_stall = 0
       pred_before = None
       pred_after = None
       if mnem == 'bnz':
           pred_before = bp_table.get(pc, 0)
           if pred_before != branch_taken:
               control_stall = branch_mispred_penalty
           bp_table[pc] = 1 if branch_taken else 0
           pred_after = bp_table[pc]
       # Update scoreboard for writes at WB
       for d in writes:
           sb_ready[d] = real_issue + 4
       # Advance for next issue
       pipe_cycle = real_issue + 1 + control_stall
       # Record trace entry
       hz = {
           'pc': pc, 'mnem': mnem, 'opcode': opcode,
           'reads': reads, 'writes': writes,
           'data_stall': data_stall, 'ctrl_stall': control_stall,
           'issue': real_issue, 'sb_before': sb_before,
           'pred_before': pred_before, 'pred_after': pred_after,
           'taken': branch_taken
       }
       hazard_trace.append(hz)
       if hazard_verbose and not quiet:
           # Compose a concise line (include binary word)
           line = 'PC %d: %s  IR=%s  reads=%s writes=%s  data_stall=%d ctrl_stall=%d issue=%d' % \
                  (pc, mnem, hex(ir), str(reads), str(writes), data_stall, control_stall, real_issue)
           print line
           if mnem == 'bnz':
               print '  BP pc=%d pred=%d -> actual=%d (after=%d)' % (pc, pred_before, branch_taken, pred_after)
# end of instruction loop     
# end of execution
if hazards_enabled and hazard_summary and not quiet:
    # Summary: show only instructions with hazards
    print '--- Hazard Summary (only stalls > 0) ---'
    for h in hazard_trace:
        if (h['data_stall'] > 0) or (h['ctrl_stall'] > 0):
            print 'PC %d: %s  data_stall=%d ctrl_stall=%d  reads=%s writes=%s' % \
                  (h['pc'], h['mnem'], h['data_stall'], h['ctrl_stall'], str(h['reads']), str(h['writes']))
            # explain why
            for s in h['reads']:
                needed = h['sb_before'][s]
                idc = h['issue'] - h['data_stall'] + 1
                if needed > idc:
                    print '   RAW hazard on r%d: ready@%d, needs@ID=%d -> stall %d' % (s, needed, idc, needed - idc)
            if h['mnem'] == 'bnz':
                print '   Branch pred=%d actual=%d' % (h['pred_before'], h['taken'])
    print '--- Branch Predictor Table (1-bit) ---'
    # print sorted by pc
    for k in sorted(bp_table.keys()):
        print 'pc %d -> %d' % (k, bp_table[k])
if cache_enabled and not quiet:
    if cache_report:
        print_cache_stats()
    if cache_dump:
        dump_cache_state()
   
