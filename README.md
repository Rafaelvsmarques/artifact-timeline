# Artifact Timeline

**PT-BR | [English](#english)**

Laboratório de reconstrução cronológica com registros **inteiramente sintéticos**. Importa CSV e snapshots SQLite estáticos em modo somente leitura, normaliza timestamps ISO-8601 para UTC, consolida duplicatas sem perder observações originais, filtra eventos e exporta JSON/CSV. Não é ferramenta forense homologada nem determina autoria ou causalidade.

## Executar

Python 3.10+, sem bibliotecas externas. Na raiz do repositório (Windows: use `py` se necessário):

```sh
python -m artifact_timeline examples/events.csv
python examples/create_sqlite.py synthetic.db
python -m artifact_timeline examples/events.csv synthetic.db
python -m artifact_timeline examples/events.csv --source workstation --format csv > timeline.csv
python -m artifact_timeline examples/events.csv --start 2026-01-03T12:30:00Z --end 2026-01-03T13:00:00Z
python -m unittest discover -s tests -v
```

O exemplo CSV contém quatro observações e três eventos únicos; duas observações com offsets distintos apontam para o mesmo instante UTC. O segundo arquivo SQLite inclui uma observação correspondente à mesma identidade semântica, preservada no relatório. Gere o arquivo SQLite somente uma vez: o script não sobrescreve arquivos existentes.

## Contrato de entrada

| Campo | Exemplo sintético |
|---|---|
| artifact_id | LAB-001 |
| source | browser |
| timestamp | 2026-01-03T09:30:00-03:00 |
| event_type | navigation |
| description | Synthetic browser event |

CSV: exatamente esses cinco campos, em UTF-8 (BOM opcional); SQLite: tabela comum `events` com os cinco campos de texto e rowid. Use uma cópia estática, fechada e consistente, sem WAL/journal ativos. O número de linha no relatório é a posição ordinal de dados, não a linha física de arquivo nem o identificador original do registro. O limite é 50.000 observações combinadas, até 20 arquivos, 25 MiB por CSV e 100 MiB por SQLite.

### Regras temporais e deduplicação

- Timestamps aceitos: `YYYY-MM-DDTHH:MM:SS[.ffffff]Z` ou com offset explícito `±HH:MM`, até ±14:00. Leap seconds, `-00:00` (offset desconhecido), datas inválidas e precisão superior a microssegundos são rejeitados.
- Sem offset? O programa **rejeita** por padrão. Informe explicitamente `--assume-offset=-03:00` apenas para conjuntos sintéticos cujo offset é conhecido; a suposição fica registrada por observação. Não há inferência de fusos por localidade ou ajuste DST automático. Para períodos com mudanças de horário, acrescente offsets individuais antes da importação.
- Ordenação UTC com seis casas decimais. Filtros incluem limite inicial e excluem o final, ambos com offset explícito.
- Deduplicação exige igualdade exata de ID do artefato, fonte, instante UTC, tipo e descrição. Observações equivalentes mantêm origem (número de entrada/nome base, posição ordinal, timestamp original e suposição de offset). IDs repetidos de fontes ou conteúdos distintos **não** são fundidos.
- Exportação JSON conserva os dados originais; CSV coloca apóstrofo antes de prefixos de fórmulas comuns para reduzir risco de execução em planilha. Não trate CSV como formato de preservação.

Validação local: 15/15 testes passaram em Python 3.12.16, incluindo subprocessos CLI e comparação SHA-256 do SQLite antes/depois de importação. CI Linux/Windows incluída, mas não executada remotamente neste ambiente.

### Arquitetura

```mermaid
flowchart LR
 CSV[CSV sintético] --> V[Validação]
 DB[(SQLite snapshot)] --> V
 V --> U[Normalização UTC]
 U --> D[Deduplicação + proveniência]
 D --> F[Filtros e ordenação]
 F --> R[JSON / CSV]
```

**Decisões:** Python stdlib elimina dependência externa; SQLite aberto via URI `mode=ro&immutable=1` e `PRAGMA query_only=ON` presume snapshot estático; rejeição de entradas ambíguas evita inferência de datas; algoritmo em memória é adequado apenas para a escala limitada do MVP.

**Caso empresarial hipotético:** um time de suporte correlaciona eventos de demonstração de login, navegador e serviço após incidente simulado. A linha do tempo mostra a sequência cronológica e divergências de offsets; não estabelece causa, origem, integridade da aquisição ou vínculo entre identidades. Não houve validação com clientes reais.

Veja [segurança e limitações](SECURITY.md), [guia de entrevista](INTERVIEW_GUIDE.md) e [uso de IA](AI_USAGE.md).

---

## English

Artifact Timeline is an offline CLI for reconstructing timelines from **synthetic-only** CSV data and static, closed SQLite snapshots. It validates explicit ISO-8601 offsets, normalizes times to UTC, retains original observations during exact semantic deduplication, sorts and filters events, and exports JSON or CSV. It is not a certified forensic tool.

### Run

Requires Python 3.10+; no external dependencies.

```sh
python -m artifact_timeline examples/events.csv
python examples/create_sqlite.py synthetic.db
python -m artifact_timeline examples/events.csv synthetic.db
python -m artifact_timeline examples/events.csv --event-type login --format csv > timeline.csv
python -m unittest discover -s tests -v
```

Input CSV must have exactly these fields: artifact_id, source, timestamp, event_type, description. A SQLite import requires an ordinary `events` table with those columns and rowid, in a consistent, closed, static snapshot with no SQLite journal/WAL sidecars. Input files are never intentionally modified; the SQLite connection is read-only and immutable. Do not feed active databases.

Use an explicit UTC offset in every timestamp. Naive timestamps are rejected unless the user supplies a fixed `--assume-offset=-03:00` or another known offset; the declared assumption is preserved. Explicit offsets override the default. No IANA time zone inference, DST conversion, clock-drift correction or leap-second support. Time filters use a half-open interval (start inclusive, end exclusive), with explicit offsets. The event key combines exact source, artifact ID, UTC instant, type and description; duplicates retain raw timestamp and provenance, and differing content or source remains separate. The export counts observations, unique events and duplicates. CSV output neutralizes common formula prefixes with an apostrophe; use JSON for raw text.

**Validation:** all 15 local tests passed on Python 3.12.16, including actual CLI subprocess tests and a before/after SHA-256 check for the SQLite input. CI matrix is supplied but was not run remotely; no performance at scale, independent security assessment or real-evidence validation has been performed.

**Limitations:** in-memory processing with explicit input limits, no source acquisition validation, no cryptographic provenance signatures, no GUI, no timezone inference, no forensic/legal guarantees. Designed for synthetic incident chronology exercises. Further information: [security](SECURITY.md), [interview guide](INTERVIEW_GUIDE.md), [AI usage](AI_USAGE.md).
