# sparql-rdfs-rewriter

A lightweight Python library for **SPARQL query rewriting**, implementing RDFS entailment (subclass, subproperty, domain, range) based on RDFLib algebra–level. Designed for **dynamic DL-Lite–style systems**, it expands queries on-the-fly without materializing triples.

---

## Overview

This project implements a **query rewriting–based RDFS entailment** purely in Python. Instead of materializing inferred triples, it transforms SPARQL algebra before execution:

```
Query → Parse → Rewrite → Execute
```

---

**Supported RDFS Fragment**

* `rdfs:subClassOf` (transitive closure)
* `rdfs:subPropertyOf` (transitive closure)
* `rdfs:domain`, inherited by subproperties
* `rdfs:range`, inherited by subproperties

Rewriting operates on triple patterns and basic graph patterns according to schema entailments.
Every BGP of the query is rewritten on its own, including those in `OPTIONAL`, `UNION` and `FILTER EXISTS` / `NOT EXISTS`.

---

**Description**

* Simple RDFS entailment via **query rewriting**
* Avoids materialization-based reasoning
* Pruning techniques for UNION explosion
    - remove duplicates
    - Prune combinations that are dominated by others
* Suitable for **dynamic, frequently updated datasets**

> Note: Does not provide full reasoning.
> * Property paths (e.g. `ex:p|ex:q`, `ex:p+`) are not rewritten.
> * Only the fragment above: no axioms about `rdfs:Resource` or containers, no consistency check.
> * `FILTER NOT EXISTS` is evaluated over the rewritten pattern, so it negates what follows from data and schema, not only the stored triples.

---

## Installation

```
pip install git+https://github.com/sati-itas/sparql-rdfs-rewriter.git
```

---

## Usage

```python
from rdflib import Graph
from sparql_rdfs_rewriter import RDFSRewriter

tbox = Graph().parse("examples/example.ttl", format="turtle")
query = """PREFIX ex: <http://example.org/>
           SELECT ?s ?o WHERE { ?s ex:memberOf ?o . }"""

rewritten = RDFSRewriter(tbox).rewrite_query_str(query)   # rdflib Query with rewritten algebra
for row in data_graph.query(rewritten):                    # data_graph: your ABox
    print(row)
```

More in `examples/example_rewrite.py` and `examples/example_domain_range.py`.

---

## Tests

From the root of the repository:

```
python -m unittest discover -s tests
```
