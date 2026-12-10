"""Ejemplos de verificación y de consola, disponibles sin archivos externos."""
from app.backend.contracts import SavedProgram
from app.backend.core.assembler import parse_assembly_to_draft

_SOURCES = (
    ("Suma de enteros", """
addi x1, x0, 7
addi x2, x0, 5
add x3, x1, x2
"""),
    ("Aritmética y lógica", """
addi x1, x0, 6
addi x2, x0, 3
sub x3, x1, x2
and x4, x1, x2
or x5, x1, x2
xor x6, x1, x2
andi x7, x1, 1
ori x8, x2, 8
slt x9, x2, x1
sll x10, x2, x9
srl x11, x1, x9
"""),
    ("Memoria little-endian", """
lui x10, 0x1
addi x5, x0, 291
sw x5, 4(x10)
lw x6, 4(x10)
"""),
    ("Bucle con contador", """
addi x1, x0, 3
bucle:
    addi x2, x2, 1
    addi x1, x1, -1
    bne x1, x0, bucle
"""),
    ("Bifurcación condicional", """
addi x1, x0, 5
addi x2, x0, 5
beq x1, x2, iguales
addi x3, x0, -1
jal x0, fin
iguales:
    addi x3, x0, 1
fin:
    addi x4, x3, 0
"""),
    ("Subrutina y retorno", """
jal x1, subrutina
addi x6, x5, 1
jal x0, fin
subrutina:
    addi x5, x0, 9
    jalr x0, 0(x1)
fin:
    addi x7, x6, 0
"""),
    ("Consola · suma de dos enteros", r"""
.data
primero: .asciz "Primer entero: "
segundo: .asciz "Segundo entero: "
salida: .asciz "Suma = "
.text
la a0, primero
li a7, 4
ecall
li a7, 5
ecall
mv t0, a0
la a0, segundo
li a7, 4
ecall
li a7, 5
ecall
add t0, t0, a0
la a0, salida
li a7, 4
ecall
mv a0, t0
li a7, 1
ecall
li a0, 10
li a7, 11
ecall
li a7, 10
ecall
"""),
    ("Consola · eco de texto y carácter", r"""
.data
inicio: .asciz "Escribe una línea: "
buffer: .space 80
otro: .asciz "Escribe un carácter: "
.text
la a0, inicio
li a7, 4
ecall
la a0, buffer
li a1, 80
li a7, 8
ecall
li a7, 4
ecall
la a0, otro
ecall
li a7, 12
ecall
li a7, 11
ecall
li a0, 10
ecall
li a7, 10
ecall
"""),
    ("Consola · contar con un bucle", """
li t0, 3
cuenta: mv a0, t0
li a7, 1
ecall
li a0, 10
li a7, 11
ecall
addi t0, t0, -1
bne t0, zero, cuenta
li a7, 10
ecall
"""),
)


def _example(number: int, title: str, text: str) -> SavedProgram:
    result = parse_assembly_to_draft(text, title)
    if result.draft is None:
        raise ValueError(f"Ejemplo {number}: {result.diagnostics}")
    return SavedProgram(f"example-{number}", result.draft)


EXAMPLES = tuple(_example(n, title, text) for n, (title, text) in enumerate(_SOURCES, 1))
