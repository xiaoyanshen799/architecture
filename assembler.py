#! python
# (c) DL, UTA, 2009 - 2018
# Fixed and completed for Python2: proper tokenization, labels, and field sizes
import sys, string

# Match execute.py architecture
wordsize = 24                                        # everything is a word
numregbits = 3                                       # actually +1, msb is indirect bit
opcodesize = 5
memloadsize = 1024                                   # change this for larger programs
numregs = 2**numregbits
opcposition = wordsize - (opcodesize + 1)            # shift value to position opcode
reg1position = opcposition - (numregbits + 1)        # first register position
reg2position = reg1position - (numregbits + 1)
memaddrimmedposition = reg2position                  # mem address or immediate at low bits

startexecptr = 0

def regval(rstr):                                    # help with reg or indirect addressing
    if len(rstr) == 0:
        return 0
    if rstr[0] == '*':
        return (int(rstr[1:]) + (1 << numregbits))
    elif rstr.isdigit():
        return int(rstr)
    else:
        return 0                                      # should not happen

mem = [0] * memloadsize                              # this is the memory load executable

# instruction mnemonic, type: (1 reg, 2 reg, reg+addr/immed, pseudoop,
#                              2 reg + addr/immed), opcode
opcodes = {
    'add': (2, 1), 'sub': (2, 2),
    'dec': (1, 3), 'inc': (1, 4),
    'ld':  (3, 7), 'st':  (3, 8), 'ldi': (3, 9),
    'bnz': (3, 12), 'brl': (3, 13),
    'ret': (1, 14),
    'int': (3, 16), 'sys': (3, 16),                 # syscalls are same as interrupts
    'vadd': (5, 17), 'vsum': (5, 18),
    'dw':  (4, 0), 'go': (3, 0), 'end': (0, 0)      # pseudo ops
}

def preprocess_line(line):
    # Strip comments and lower-case, return tokens
    if ';' in line:
        line = line[:line.index(';')]
    line = string.lower(line)
    tokens = string.split(line)
    return tokens

def build_symbol_table(lines):
    global startexecptr
    symboltable = {}
    curaddr = 0
    for raw in lines:
        tokens = preprocess_line(raw)
        if not tokens:
            continue
        # Address override
        if tokens[0].isdigit():
            curaddr = int(tokens[0])
            tokens = tokens[1:]
            if not tokens:
                continue
        # Label at start
        if tokens and tokens[0].startswith('.'):
            symboltable[tokens[0]] = curaddr
            tokens = tokens[1:]
            if not tokens:
                continue
        mnem = tokens[0]
        if mnem == 'go':
            # record start, no memory consumed
            if len(tokens) > 1 and tokens[1].isdigit():
                startexecptr = int(tokens[1]) & ((2**wordsize) - 1)
            continue
        if mnem == 'end':
            # no memory consumed
            continue
        # Any instruction or dw consumes one word
        curaddr += 1
    return symboltable

def assemble(lines, symboltable):
    global startexecptr
    curaddr = 0
    for raw in lines:
        tokens = preprocess_line(raw)
        if not tokens:
            continue
        # Address override
        if tokens[0].isdigit():
            curaddr = int(tokens[0])
            tokens = tokens[1:]
            if not tokens:
                continue
        # Leading label
        if tokens and tokens[0].startswith('.'):
            tokens = tokens[1:]
            if not tokens:
                continue
        mnem = tokens[0]
        if mnem == 'go':
            if len(tokens) > 1 and tokens[1].isdigit():
                startexecptr = int(tokens[1]) & ((2**wordsize) - 1)
            continue
        if mnem == 'end':
            continue
        if not opcodes.has_key(mnem):
            # Unknown token; skip safely
            continue
        instype, opcode = opcodes[mnem]
        memdata = (opcode << opcposition)
        if instype == 4:                               # dw literal
            if len(tokens) > 1:
                valtok = tokens[1]
                if valtok.isdigit():
                    memdata = int(valtok) & ((2**wordsize) - 1)
                else:
                    # allow labels for dw too
                    memdata = (symboltable.get(valtok, 0)) & ((2**wordsize) - 1)
            else:
                memdata = 0
        elif instype == 1:                             # one reg
            memdata += (regval(tokens[1]) << reg1position)
        elif instype == 2:                             # two regs
            memdata += (regval(tokens[1]) << reg1position)
            memdata += (regval(tokens[2]) << reg2position)
        elif instype == 3:                             # reg + addr/immed
            # tokens: mnem rX addrOrLabel
            memdata += (regval(tokens[1]) << reg1position)
            atok = tokens[2]
            if atok.isdigit():
                memaddr = int(atok)
            else:
                memaddr = symboltable.get(atok, 0)
            memdata += memaddr
        elif instype == 5:                             # 2 regs + addr/immed
            memdata += (regval(tokens[1]) << reg1position)
            memdata += (regval(tokens[2]) << reg2position)
            atok = tokens[3]
            if atok.isdigit():
                memaddr = int(atok)
            else:
                memaddr = symboltable.get(atok, 0)
            memdata += memaddr
        # store and advance
        if 0 <= curaddr < memloadsize:
            mem[curaddr] = memdata & ((2**wordsize) - 1)
        curaddr += 1

def main():
    # Read source
    infile = open('in.asm', 'r')
    lines = infile.readlines()
    infile.close()
    # Pass 1: symbols and start pc
    symtab = build_symbol_table(lines)
    # Pass 2: assemble
    assemble(lines, symtab)
    # Write output
    outfile = open('a.out', 'w')
    outfile.write('go ' + '%d' % startexecptr)
    outfile.write('\n')
    for i in range(memloadsize):
        outfile.write(hex(mem[i]) + '    ' + '%d' % i)
        outfile.write('\n')
    outfile.close()

if __name__ == '__main__':
    main()
