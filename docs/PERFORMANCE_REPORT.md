# Measured solver performance

Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 142 Stepping 10, GenuineIntel

Four synthetic sections, twelve requirements, three seeds per method and a three-second search budget per run. Wall time includes model construction. Peak resident memory samples include the interpreter and loaded libraries. Runs were sequential on the developer machine.

| Mode | Solver | Valid runs | Wall mean / median (s) | Penalty best / worst | Wall SD (s) | Peak MiB |
|---|---|---:|---:|---:|---:|---:|
| weekly | CP-SAT | 3/3 | 0.23 / 0.23 | 40 / 40 | 0.03 | 112.4 |
| weekly | Genetic | 3/3 | 2.27 / 2.37 | 40 / 40 | 0.28 | 110.4 |
| weekly | Memetic | 3/3 | 3.00 / 3.00 | 40 / 40 | 0.00 | 110.4 |
| adjusted | CP-SAT | 3/3 | 1.41 / 1.30 | 160 / 190 | 0.23 | 128.7 |
| adjusted | Genetic | 3/3 | 3.01 / 3.01 | 820 / 1000 | 0.01 | 116.4 |
| adjusted | Memetic | 3/3 | 3.01 / 3.01 | 850 / 940 | 0.01 | 116.4 |
