; Extra code for the Steam program (build 21138995) and the GOG program (3.2.1299).
;
; The bitmap font class keeps 256 glyph records and truncates every character
; code to one byte. The four glyph hooks below keep records for codes 0x100 to
; 0xFFFF in separate tables, one per loaded font, and return an index that makes
; the original "font + index * 4" addressing land in the right table.
; load_package opens TurokCN.kpf right after game.kpf.
;
; tools/patch_code.py assembles this file with NASM, once for each edition, and writes
; patch.json. It defines NEW_CODE, NEW_DATA, FONT, PACKAGES and FILES from the table in
; exe.py. The font addresses below are those of the Steam program, FONT is the distance
; to add.

bits 64
default rel

%define BASE   0x140000000
%define CODE   (BASE + NEW_CODE)
%define DATA   (BASE + NEW_DATA)
%define SLOTS  16
%define TABLE  (65536 * 20)

; NASM makes RIP-relative references to labels only, so addresses outside this
; file are written as an offset from "start".
%define AT(a)  start + ((a) - CODE)
%define slots  AT(DATA)                 ; font pointers
%define next   AT(DATA + SLOTS * 8)     ; next slot to hand out
%define tables AT(DATA + 0x1000)        ; SLOTS tables of 65536 records, 20 bytes each

org CODE
start:

; in: eax = code, %1 = font.  out: %2 = record index in dwords, relative to font.
; %3 = 1 hands out a slot when the font has none.  Uses r8, r9, r10 and flags.
%macro lookup 3
    cmp     eax, 0x100
    jb      %%low
    cmp     eax, 0xffff
    ja      %%low
    lea     r10, [slots]
    xor     r9d, r9d
%%scan:
    cmp     [r10 + r9 * 8], %1
    je      %%found
    inc     r9d
    cmp     r9d, SLOTS
    jb      %%scan
%if %3
    mov     r9d, [next]
    lea     r8d, [r9 + 1]
    and     r8d, SLOTS - 1
    mov     [next], r8d
    mov     [r10 + r9 * 8], %1
%else
    jmp     %%low
%endif
%%found:
    mov     r8d, eax
    lea     r10, [r8 + r8 * 4]
    imul    r9, r9, TABLE
    lea     r9, [r9 + r10 * 4]
    lea     r10, [tables]
    add     r9, r10
    sub     r9, %1
    sar     r9, 2
    mov     %2, r9
    jmp     %%done
%%low:
    movzx   r8d, al
    lea     %2, [r8 + r8 * 4]
%%done:
%endmacro

; kfont parser: rdi = record index for the code just read into eax
glyph_parse:
    lookup  r14, rdi, 1
    jmp     BASE + FONT + 0x2927b8

; text drawing: ecx = code, r12 = record index
glyph_draw:
    mov     eax, ecx
    cmp     eax, 0x100
    jae     .wide
.narrow:
    movzx   esi, cl
    lea     r12, [rsi + rsi * 4]
    cmp     byte [rdi + 0x1404], 0
    jmp     BASE + FONT + 0x292ae4
.wide:
    cmp     byte [rdi + 0x1402], 0
    jne     .narrow
    movzx   esi, cl
    lookup  rdi, r12, 0
    jmp     BASE + FONT + 0x292ae6     ; no accent offset

; text width: eax = code, rax = record index
glyph_width:
    lookup  rsi, rax, 0
    jmp     BASE + FONT + 0x2935c1

; text height: eax = code, rcx = record index
glyph_height:
    lookup  rsi, rcx, 0
    inc     rdx
    mov     [rsp + 0x30], rdx
    jmp     BASE + FONT + 0x2936fc

; replaces "call workshop_packages" after game.kpf has been opened
load_package:
    sub     rsp, 0x28
    mov     rax, [AT(BASE + FILES)]
    lea     rcx, [AT(BASE + FILES)]
    lea     rdx, [package_name]
    mov     r8d, 0x10           ; a missing file is not an error
    call    [rax + 0x28]
    add     rsp, 0x28
    jmp     BASE + PACKAGES

align 16
package_name:
    db      "TurokCN.kpf", 0
align 16
labels:                         ; read by patch_code.py, removed from the output
    dq      glyph_parse, glyph_draw, glyph_width, glyph_height, load_package
