# Interview guide / Guia de entrevista

Artifact Timeline is an AI-assisted learning prototype for junior data engineering, support, automation and digital forensics. Discuss it as a synthetic example, not evidence of production or legal validation.

## Perguntas para dominar

1. **Por que UTC?** Offsets diferentes podem representar o mesmo instante; padronizar possibilita comparar e ordenar. Um timestamp sem offset é ambíguo.
2. **Como tratar DST?** Um offset fixo não modela uma região com regras históricas. Por isso o protótipo rejeita timestamps ambíguos e registra suposições explícitas; idealmente extrair offset por evento.
3. **Como a deduplicação funciona?** Uma chave de cinco campos mantém fontes, artefatos, conteúdo e tipo distintos e agrega apenas eventos semanticamente idênticos, preservando cada observação.
4. **Qual risco de deduplicar?** Dois eventos reais podem coincidir em todos os campos. Observações são preservadas; não se deve interpretar eventos únicos como uma contagem de ações reais.
5. **O que `immutable=1` faz?** Declara a base imutável para SQLite e evita locking/journaling. Não deve ser aplicado a uma base em alteração; requer snapshot consistente previamente preparado.
6. **Por que intervalo semiaberto?** Permite janelas consecutivas sem duplicação de eventos no limite.
7. **Por que digest de identidade não prova autenticidade?** É gerado de uma representação canônica dos campos importados; qualquer pessoa pode recomputar. Falta aquisição confiável e assinatura independente.
8. **Qual o próximo passo?** Preservação da origem e hashes, clock drift/timezone evidence, processamento externo/streaming, testes de formatos e avaliação independente.

## Exercises

- Run the included CSV and SQLite demos, explain why six observations become four events.
- Add a timestamp at midnight in a different offset and verify day rollover.
- Write a test where the same artifact ID and instant have different event types.
- Design source hashes and immutable storage without writing to source media.
- Generate a synthetic load test and report actual hardware, sample size, time and memory; do not invent throughput.
- Explain the limitations of inferring causation from proximity in time.

Use truthful wording: “Built with AI assistance, exercised on synthetic snapshots, with local tests.” Claim independent proficiency only after studying and reproducing the workflow personally.
