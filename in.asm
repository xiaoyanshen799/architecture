; Vector add demo: [1,2,3] + [4,5,6] -> [5,7,9]
       go   0
0      ldi  1 .veca      ; r1 -> vector A (also destination)
       ldi  2 .vecb      ; r2 -> vector B
       vadd 1 2 3        ; add 3 elements, store into vector A
       ldi  4 .veca      ; r4 -> result vector
       vsum 5 4 3        ; r5 gets sum of result vector (5+7+9)
       sys  1 16
       dw   0
.veca  dw   1
       dw   2
       dw   3
.vecb  dw   4
       dw   5
       dw   6
16     dw   0
       end
