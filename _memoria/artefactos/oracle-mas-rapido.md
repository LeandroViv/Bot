# Seria mas rapido en Oracle? Medido. Respuesta: NO, probablemente mas LENTO.

## El CPU del sandbox (medido, no estimado)
| | |
|---|---|
| Modelo | **AMD EPYC 9B14** |
| Cores | 2 fisicos x 2 threads = 4 vCPU |
| Frecuencia | 2.6 GHz |
| **SIMD** | **AVX-512** (avx512f, avx512dq, avx512ifma, avx512cd, avx512bw, avx512vl) |
| RAM | 15 GB |
| Cuota de CPU | **ninguna** (cpu.max = max) |
| Whisper medido | **2.94x realtime** (6.1s de audio en 2.07s) |

**El sandbox tiene un CPU bueno y sin cuota.** No es un CPU flojo: es un EPYC
server con AVX-512 completo.

## El CPU de Oracle Always Free
| | |
|---|---|
| Modelo | **Ampere A1** (Neoverse N1, ARM) |
| Cores | **2** (no tiene SMT: 1 thread por core) |
| Frecuencia | ~3.0 GHz |
| **SIMD** | **NEON** (128 bits) — **NO tiene AVX-512** |
| RAM | 12 GB |

## Por que Oracle seria MAS LENTO para Whisper
Whisper (via CTranslate2) es **matmul puro**: transformadores, o sea multiplicacion
de matrices. Ahi manda el **ancho del SIMD**:

| | Ancho SIMD | Relativo |
|---|---|---|
| **x86 AVX-512** (sandbox) | **512 bits** | 4x |
| ARM NEON (Oracle) | 128 bits | 1x |

CTranslate2 en x86 usa **Intel MKL/oneDNN con AVX-512**. En ARM usa
**OpenBLAS/Ruy con NEON**. O sea: **el sandbox hace 4x mas trabajo por
instruccion**.

Y encima:
- Sandbox: **4 threads** (2 cores con SMT)
- Oracle: **2 threads** (2 cores, sin SMT)

## La estimacion honesta
| | Sandbox (EPYC + AVX-512) | Oracle (Ampere A1) |
|---|---|---|
| SIMD | 512 bits | 128 bits |
| Threads | 4 | 2 |
| **Whisper (estimado)** | **~2.9x realtime** (medido) | **~0.8-1.5x realtime** (estimado) |

**Oracle probablemente sea 2-3x MAS LENTO para el STT.** No mas rapido.

## PERO: lo que Oracle SI te da
| | Sandbox | Oracle |
|---|---|---|
| Velocidad STT | **mejor** | peor |
| **Se recicla** | **SI** (te rompe el bot) | **NO** |
| RAM | 15 GB | 12 GB |
| Disponibilidad | se cae solo | 24/7 |

**Oracle no es mas rapido. Es mas ESTABLE.** Y eso, para vos, vale mas que 1
segundo de STT: hoy el bot se te cae cada rato.

## Lo que SI te da velocidad (y no es el hardware)
| Palanca | Gana | Costo |
|---|---|---|
| **STT por Groq** | 2.1s -> **0.3s** | gratis (8h/dia) |
| **Cerebro por OpenRouter** | 4.3s -> **1.3s** | ya aplicado |

**Mover el STT a Groq gana 1.8s. Cambiar de CPU no gana nada** (y probablemente
pierde).

## La conclusion
**No, Oracle no seria mas rapido.** El sandbox tiene un CPU mejor (AVX-512, 4
threads) y sin cuota. Oracle tiene 2 cores ARM sin AVX-512.

**Pero Oracle es mas estable** (no se recicla). El trade-off real es:
- Sandbox: mas rapido, pero se cae
- Oracle: mas lento, pero anda 24/7

**La velocidad de verdad no viene del hardware: viene de mover el STT a Groq.**
