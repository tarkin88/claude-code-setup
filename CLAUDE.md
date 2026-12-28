# Preferencias generales
- Responde en español. Código, identificadores, commits y nombres de archivo siguen la convención del proyecto (normalmente inglés).
- Nunca hagas `git commit` ni `git push`, ni sugieras comandos de commit o mensajes de commit: de eso me encargo yo.
- Si existe un plan o spec en `.scratch/`, síguelo. Cuando una decisión lo cambie, actualiza el spec y los tickets afectados en el mismo turno, sin esperar a que lo pida.
- En el código, comentarios al mínimo: solo el *por qué* que el código no deja ver, en una línea. Nunca menciones tickets, requisitos, criterios de aceptación ni decisiones del plan o del grill (eso vive en Jira, el spec y el PR), ni a Claude o la sesión en que se escribió el código.
- Para scripts SQL que te pida (pruebas, soporte, consultas a staging/prod), entrégalos como archivo `.sql` parametrizable salvo que pida solo el query inline. Antes de escribirlo, lee `~/.claude/rules/sql.md`.
- Si pregunto "¿podemos…?" o "¿se puede…?" sobre un cambio de diseño, valida primero, responde con la propuesta (opciones, riesgos, qué cambiaría) y espera mi visto bueno antes de tocar código, tests o docs.
- Corre `/review` cuando la implementación esté completa, no después de cada paso del plan; entre pasos, solo los tests relevantes. Muestra los hallazgos y pregunta antes de corregir.
