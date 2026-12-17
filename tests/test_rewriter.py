"""Tests for RDFSRewriter: subproperty, subclass and domain rewriting, also inside
FILTER (NOT) EXISTS and with several BGPs (OPTIONAL).

Run: python -m unittest discover -s tests
"""
import unittest

from rdflib import Graph, Namespace, RDF, RDFS

from sparql_rdfs_rewriter.rewriter import RDFSRewriter

S = Namespace("http://example.org/Situ#")
D = Namespace("http://example.org/data#")
PREFIX = "PREFIX pre: <http://example.org/Situ#> PREFIX d: <http://example.org/data#> "


def schema():
    t = Graph()
    for p in ("blockedFront", "blockedLeft", "blockedRight"):
        t.add((S[p], RDFS.subPropertyOf, S.blocked))
    t.add((S.StopPoint, RDFS.subClassOf, S.Obstacle))
    t.add((S.hasSign, RDFS.domain, S.Signed))
    return t


def data():
    """Lanes A, B, C near ego, each lane carries a different fact, so every case has
    its own expected answer: B is blocked via the subproperty blockedLeft, a StopPoint
    (subclass of Obstacle) is on C, and A has a sign (hasSign, domain Signed)."""
    g = Graph()
    for lane in (D.A, D.B, D.C):
        g.add((D.ego, S.near, lane))
    g.add((D.ego, S.blockedLeft, D.B))
    g.add((D.sp, RDF.type, S.StopPoint))
    g.add((D.sp, S.isOnLane, D.C))
    g.add((D.A, S.hasSign, D.sign))
    return g


def short(term):
    return "-" if term is None else str(term).split("#")[-1]


class RewriterTest(unittest.TestCase):
    def setUp(self):
        self.rewriter = RDFSRewriter(schema())
        self.graph = data()

    def answers(self, query):
        q = self.rewriter.rewrite_query_str(PREFIX + query)
        return sorted(tuple(short(x) for x in row) for row in self.graph.query(q))

    def test_plain_bgp_subproperty(self):
        self.assertEqual(self.answers("SELECT ?l WHERE { d:ego pre:blocked ?l }"), [("B",)])

    def test_plain_bgp_subclass(self):
        self.assertEqual(self.answers("SELECT ?o WHERE { ?o a pre:Obstacle }"), [("sp",)])

    def test_plain_bgp_domain(self):
        self.assertEqual(self.answers("SELECT ?l WHERE { ?l a pre:Signed }"), [("A",)])

    def test_not_exists_subproperty(self):
        q = "SELECT ?l WHERE { d:ego pre:near ?l . FILTER NOT EXISTS { d:ego pre:blocked ?l } }"
        self.assertEqual(self.answers(q), [("A",), ("C",)])

    def test_not_exists_subclass(self):
        q = ("SELECT ?l WHERE { d:ego pre:near ?l . "
             "FILTER NOT EXISTS { ?o a pre:Obstacle ; pre:isOnLane ?l } }")
        self.assertEqual(self.answers(q), [("A",), ("B",)])

    def test_not_exists_domain(self):
        q = "SELECT ?l WHERE { d:ego pre:near ?l . FILTER NOT EXISTS { ?l a pre:Signed } }"
        self.assertEqual(self.answers(q), [("B",), ("C",)])

    def test_exists_subproperty(self):
        q = "SELECT ?l WHERE { d:ego pre:near ?l . FILTER EXISTS { d:ego pre:blocked ?l } }"
        self.assertEqual(self.answers(q), [("B",)])

    def test_not_exists_leaf_property(self):
        # blockedLeft has no subproperties: the pattern stays as it is
        q = "SELECT ?l WHERE { d:ego pre:near ?l . FILTER NOT EXISTS { d:ego pre:blockedLeft ?l } }"
        self.assertEqual(self.answers(q), [("A",), ("C",)])

    def test_outer_and_inner_bgp_both_rewritten(self):
        # outer BGP (subclass) and NOT EXISTS (subproperty) each keep their own triples;
        # a second StopPoint on the blocked lane B must be excluded by the inner pattern
        self.graph.add((D.sp2, RDF.type, S.StopPoint))
        self.graph.add((D.sp2, S.isOnLane, D.B))
        q = ("SELECT ?o ?l WHERE { ?o a pre:Obstacle ; pre:isOnLane ?l . "
             "FILTER NOT EXISTS { d:ego pre:blocked ?l } }")
        self.assertEqual(self.answers(q), [("sp", "C")])

    def test_nested_not_exists(self):
        # keeps lanes that are not (blocked and without a sign); A is blocked here too,
        # but has a sign (domain of hasSign), so only the innermost rewriting keeps it
        self.graph.add((D.ego, S.blockedRight, D.A))
        q = ("SELECT ?l WHERE { d:ego pre:near ?l . FILTER NOT EXISTS { "
             "d:ego pre:blocked ?l . FILTER NOT EXISTS { ?l a pre:Signed } } }")
        self.assertEqual(self.answers(q), [("A",), ("C",)])

    def test_optional_keeps_its_own_bgp(self):
        q = ("SELECT ?l ?b WHERE { d:ego pre:near ?l . "
             "OPTIONAL { d:ego pre:blocked ?b . FILTER(?b = ?l) } }")
        self.assertEqual(self.answers(q), [("A", "-"), ("B", "B"), ("C", "-")])

    def test_rewrite_query_matches_rewrite_query_str(self):
        q = PREFIX + "SELECT ?l WHERE { d:ego pre:near ?l . FILTER NOT EXISTS { d:ego pre:blocked ?l } }"
        parsed = self.rewriter.parser.parse(q)
        a = sorted(short(row[0]) for row in self.graph.query(self.rewriter.rewrite_query(parsed)))
        b = sorted(short(row[0]) for row in self.graph.query(self.rewriter.rewrite_query_str(q)))
        self.assertEqual(a, ["A", "C"])
        self.assertEqual(b, ["A", "C"])

    def test_empty_bgp_unchanged(self):
        # rdflib translates a group without triples to an empty BGP; it stays as it is
        self.assertEqual(self.answers("SELECT ?x WHERE { BIND(1 AS ?x) }"), [("1",)])


class CompletenessUnderNegationTest(unittest.TestCase):
    """Under NOT EXISTS a missing subterm makes an answer wrong in the unsafe direction
    (a blocked lane counts as free). Each case has lanes A and B near ego; only B carries
    the fact, so the expected answer is always A alone."""

    NOT_BLOCKED = "SELECT ?l WHERE { d:ego pre:near ?l . FILTER NOT EXISTS { d:ego pre:blocked ?l } }"

    def answers(self, tbox, facts, query):
        g = Graph()
        g.add((D.ego, S.near, D.A))
        g.add((D.ego, S.near, D.B))
        for t in facts:
            g.add(t)
        q = RDFSRewriter(tbox).rewrite_query_str(PREFIX + query)
        return sorted(short(row[0]) for row in g.query(q))

    def test_each_subproperty(self):
        tbox = schema()
        for p in ("blockedFront", "blockedLeft", "blockedRight"):
            with self.subTest(subproperty=p):
                self.assertEqual(self.answers(tbox, [(D.ego, S[p], D.B)], self.NOT_BLOCKED), ["A"])

    def test_two_level_subproperty_chain(self):
        # blockedLeftHard ⊑ blockedLeft ⊑ blocked: needs the transitive closure
        tbox = schema()
        tbox.add((S.blockedLeftHard, RDFS.subPropertyOf, S.blockedLeft))
        facts = [(D.ego, S.blockedLeftHard, D.B)]
        self.assertEqual(self.answers(tbox, facts, self.NOT_BLOCKED), ["A"])

    def test_subproperty_of_two_superproperties(self):
        # hasLaneClosure ⊑ hasTrafficDevice and hasLaneClosure ⊑ restricted (as in TBox v1.3.2)
        tbox = Graph()
        tbox.add((S.hasLaneClosure, RDFS.subPropertyOf, S.hasTrafficDevice))
        tbox.add((S.hasLaneClosure, RDFS.subPropertyOf, S.restricted))
        facts = [(D.ego, S.hasLaneClosure, D.B)]
        for sup in ("restricted", "hasTrafficDevice"):
            with self.subTest(superproperty=sup):
                q = ("SELECT ?l WHERE { d:ego pre:near ?l . "
                     f"FILTER NOT EXISTS {{ d:ego pre:{sup} ?l }} }}")
                self.assertEqual(self.answers(tbox, facts, q), ["A"])

    def test_domain_via_subproperty_and_subclass(self):
        not_signed = "SELECT ?l WHERE { d:ego pre:near ?l . FILTER NOT EXISTS { ?l a pre:Signed } }"
        with self.subTest(case="subproperty of hasSign"):
            # hasNoEntrySign ⊑ hasSign, domain(hasSign) = Signed  =>  B is Signed
            tbox = schema()
            tbox.add((S.hasNoEntrySign, RDFS.subPropertyOf, S.hasSign))
            self.assertEqual(self.answers(tbox, [(D.B, S.hasNoEntrySign, D.sign)], not_signed), ["A"])
        with self.subTest(case="domain is a subclass of Signed"):
            # domain(hasLaneSign) = SignedLane ⊑ Signed  =>  B is Signed
            tbox = schema()
            tbox.add((S.hasLaneSign, RDFS.domain, S.SignedLane))
            tbox.add((S.SignedLane, RDFS.subClassOf, S.Signed))
            self.assertEqual(self.answers(tbox, [(D.B, S.hasLaneSign, D.sign)], not_signed), ["A"])
        with self.subTest(case="range via a subproperty"):
            # hasSignedLane ⊑ signsLane, range(signsLane) = Signed  =>  B is Signed
            tbox = schema()
            tbox.add((S.signsLane, RDFS.range, S.Signed))
            tbox.add((S.hasSignedLane, RDFS.subPropertyOf, S.signsLane))
            self.assertEqual(self.answers(tbox, [(D.sign, S.hasSignedLane, D.B)], not_signed), ["A"])


if __name__ == "__main__":
    unittest.main()
