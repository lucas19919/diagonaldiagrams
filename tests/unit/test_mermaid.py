"""The Mermaid parser: every line is drawn, said another way, or refused; never quietly changed.
Run: py -3 -m unittest discover tests/unit"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from diagonaldiagrams.errors import SpecError  # noqa: E402
from diagonaldiagrams.mermaid import _mermaid_kind, _mermaid_spec  # noqa: E402
from diagonaldiagrams.mermaid_more import chart  # noqa: E402


def edges(spec):
    """Each edge as "a>b", with its label and marks after it."""
    return [f"{e['from']}>{e['to']}" + "".join(f" {v if k in ('label', 'arrow') else k}" for k, v in e.items() if k not in ("from", "to"))
            for e in spec["edges"]]


class Case(unittest.TestCase):
    head = ""

    def read(self, *lines, warns=()):
        spec = _mermaid_spec("\n".join([self.head, *lines]))
        self.assertEqual(spec.get("_errors", []), [])
        said = [w["msg"] for w in spec.get("_warnings", [])]
        self.assertEqual(len(said), len(warns), said)
        for want, msg in zip(warns, said):
            self.assertIn(want, msg)
        return spec

    def refused(self, *lines):
        errors = _mermaid_spec("\n".join([self.head, *lines])).get("_errors")
        self.assertTrue(errors, "accepted")
        self.assertTrue(all(e["fix"] for e in errors))
        return errors[0]["msg"]


class Flowchart(Case):
    head = "flowchart TD"

    def names(self, *lines, **kw):
        return {n["id"]: n["name"] for n in self.read(*lines, **kw)["nodes"]}

    def test_links(self):
        for text, want in {
            "A --> B": "A>B", "A---B": "A>B none", "A <--> B": "A>B both", "A ~~~ B": "A>B hidden", "A <-- B": "B>A",
            "A -.-> B": "A>B async", "A -.- B": "A>B async none", "A ==> B": "A>B focal", "A ----> B": "A>B",
            "A --yes--> B": "A>B yes", "A -- yes --> B": "A>B yes", "A -->|yes| B": "A>B yes", "A-->|yes|B": "A>B yes",
            "A -- yes --- B": "A>B yes none", "A -.maybe.-> B": "A>B maybe async", "A ==big==> B": "A>B big focal",
            "A <-- both --> B": "A>B both both", 'A -->|"a|b; c (d)"| B': "A>B a|b; c (d)", 'A -- "a --> b" --> B': "A>B a --> b",
            "A e1@--> B": "A>B", "A:::x-->B": "A>B",
        }.items():
            with self.subTest(text):
                self.assertEqual(edges(self.read(text)), [want])

    def test_cross_and_circle_ends_are_said(self):
        for text, want in {"A --x B": "A>B", "A --o B": "A>B", "A o--o B": "A>B both"}.items():
            self.assertEqual(edges(self.read(text, warns=["cross and circle"])), [want])
        self.assertIn("--ok", self.refused("A --ok--> B"))  # Mermaid reads a circle arrow to a node "k"

    def test_chains_and_ampersands(self):
        self.assertEqual(edges(self.read("A --> B & C --> D")), ["A>B", "A>C", "B>D", "C>D"])

    def test_ids(self):
        got = self.names("api-gw[API] --> user.svc[Users]", "a-b-c---d_1", "Ä1 --> 開始")
        self.assertEqual(got, {"api-gw": "API", "user.svc": "Users", "a-b-c": "a-b-c", "d_1": "d_1", "Ä1": "Ä1", "開始": "開始"})

    def test_nodes_named_like_keywords(self):
        got = self.names("Click[User clicks] --> Style", "style --> Class", "Direction --> end1", "subgraphs --> x")
        self.assertEqual(set(got), {"Click", "Style", "style", "Class", "Direction", "end1", "subgraphs", "x"})

    def test_labels(self):
        for text, want in {
            '"a; b"': "a; b", '"#quot;hi#quot; #35;1 &lt;5"': '"hi" #1 <5', '"a<br/>b"': "a b", '"<b>Auth</b>"': "Auth",
            '"`**Bold** and _it_ snake_case`"': "Bold and it snake_case", '"List<T>"': "List<T>", "User's": "User's",
            '"x (y) [z]"': "x (y) [z]", "f(x)": "f(x)", '"2**3"': "2**3",
        }.items():
            with self.subTest(text):
                self.assertEqual(self.names(f"A[{text}] --> B")["A"], want)
        self.assertEqual(self.names('A["one', 'two"] --> B')["A"], "one two")

    def test_shapes(self):
        spec = self.read("a([x]) --> b((x)) --> c{x} --> d[(x)] --> e[/x\\] --> f>x] --> g{{x}}", 'h@{ shape: cyl, label: "Orders, new" }',
                         "i@{ shape: diam,", 'label: "Ok?" }')
        self.assertEqual([(n["name"], n.get("shape"), n.get("tag")) for n in spec["nodes"]],
                         [("x", "oval", None), ("x", "oval", None), ("x", "diamond", None), ("x", None, "DB"), ("x", None, None),
                          ("x", None, None), ("x", None, None), ("Orders, new", None, "DB"), ("Ok?", "diamond", None)])

    def test_comments_init_fence_and_accessibility(self):
        text = ("```mermaid\n%%{init: {\n 'theme': 'dark'\n}}%%\nflowchart TD\n  accTitle: T\n  accDescr {\n  long --> text\n  }\n"
                "  A --> B %% a note\n  %% C --> D\n```\n")
        self.assertEqual(_mermaid_kind(text), "flow")
        spec = _mermaid_spec(text)
        self.assertEqual((edges(spec), spec.get("_errors"), spec.get("_warnings")), (["A>B"], None, None))

    def test_an_error_names_its_line_in_the_file(self):
        self.assertIn("line 7", _mermaid_spec("---\ntitle: T\n---\n%%{init: {\n}}%%\nflowchart TD\n A[x --> B")["_errors"][0]["msg"])

    def test_statements_on_one_line(self):
        self.assertEqual(edges(_mermaid_spec("graph TD;A-->B;B-->C;")), ["A>B", "B>C"])

    def test_directions(self):
        for head, want, warns in (("LR", "LR", 0), ("TD", None, 0), ("TB", None, 0), ("RL", "LR", 1), ("BT", None, 1)):
            spec = _mermaid_spec(f"flowchart {head}\nA --> B")
            self.assertEqual((spec.get("direction"), len(spec.get("_warnings", []))), (want, warns), head)
        self.assertIn("sideways", _mermaid_spec("flowchart sideways\nA --> B")["_errors"][0]["msg"])
        self.assertIn("A --> B", _mermaid_spec("flowchart TD A --> B")["_errors"][0]["msg"])

    def test_nested_subgraphs(self):
        spec = self.read("subgraph o [Outer]", "subgraph i [Inner]", "A --> B", "end", "C", "end")
        self.assertEqual(spec["groups"], [{"id": "o", "name": "Outer"}, {"id": "i", "name": "Inner", "parent": "o"}])
        self.assertEqual([n.get("group") for n in spec["nodes"]], ["i", "i", "o"])

    def test_arrows_to_a_subgraph(self):
        spec = self.read("A --> s", "subgraph s [Core]", "B --> C --> D", "end", "subgraph t", "s --> E", "end",
                         warns=["to the subgraph 'Core' is drawn to its box 'B'", "from the subgraph 'Core' is drawn from its box 'D'"])
        self.assertEqual(edges(spec), ["A>B", "B>C", "C>D", "D>E"])
        self.assertNotIn("s", [n["id"] for n in spec["nodes"]])  # no stray box, wherever the arrow is written
        spec = self.read("A --> s", "subgraph s [Core]", "end")  # an empty one is a box
        self.assertEqual((spec["nodes"][1], spec["groups"]), ({"id": "s", "name": "Core"}, []))

    def test_classes(self):
        self.assertEqual([n.get("focal") for n in self.read("A:::focal --> B", "class B accent")["nodes"]], [True, True])
        spec = self.read("A:::primary --> B:::primary --> C:::primary", "classDef primary fill:red", warns=["styling"])
        self.assertFalse(any("focal" in n for n in spec["nodes"]))  # a class on every node is a color

    def test_what_cannot_be_read_is_refused(self):
        for text in ("A[Start --> B", 'A["Start] --> B\nC["x"] --> D', "A -->", "--> B", "A B", "end", "subgraph x\nA --> B"):
            with self.subTest(text):
                self.refused(text)


class Sequence(Case):
    head = "sequenceDiagram"

    def messages(self, *lines, **kw):
        return [f"{m['from']}>{m['to']}: {m['label']}" + "".join(" /" + k for k in ("reply", "async") if m.get(k))
                for m in self.read(*lines, **kw)["messages"]]

    def test_arrows(self):
        for text, want in {
            "A->>B: x": "A>B: x", "A-->>B: x": "A>B: x /reply", "A-)B: x": "A>B: x /async", "A--)B: x": "A>B: x /reply /async",
            "A-xB: x": "A>B: x (lost)", "A->>+B: x": "A>B: x", "B-->>-A: x": "B>A: x /reply", "A->B: x": "A>B: x", "B-->>A": "B>A:  /reply",
            "web-app->>api-gw: a->b: c": "web-app>api-gw: a->b: c", "web-xapp->>db: q": "web-xapp>db: q", "A->>B: check; save": "A>B: check; save",
            "Titles->>B: x": "Titles>B: x", "Loop worker->>B: x": "Loop worker>B: x", "Note->>B: x": "Note>B: x",
        }.items():
            with self.subTest(text):
                self.assertEqual(self.messages(text), [want])
        self.assertEqual(self.messages("A<<->>B: x"), ["A>B: x", "B>A:  /reply"])

    def test_blocks_become_guards(self):
        got = self.messages("alt in stock", "A->>B: ship", "else sold out", "loop each day", "A->>B: wait", "end", "end", "A->>B: done")
        self.assertEqual(got, ["A>B: [in stock] ship", "A>B: [else: sold out] [loop: each day] wait", "A>B: done"])

    def test_notes_stand_on_a_message(self):
        self.assertEqual(self.messages("Note over A: first", "A->>B: pay", "Note right of B: on fail -> retry: twice"),
                         ["A>B: pay (first) (on fail -> retry: twice)"])
        self.assertEqual([a["id"] for a in self.read("A->>B: x", "Note over A,B: a->b")["actors"]], ["A", "B"])
        self.refused("Note over A: alone")

    def test_actors(self):
        spec = self.read("participant A as API<br/>v2", "actor Bob", 'participant "Web App" as W', "box Aqua Core team", "participant D",
                         "end", "W->>D: x")
        self.assertEqual(spec["actors"], [{"id": "A", "name": "API v2"}, {"id": "Bob", "name": "Bob", "tag": "USER"},
                                          {"id": "W", "name": "Web App"}, {"id": "D", "name": "D", "tag": "Core team"}])

    def test_autonumber_and_title(self):
        spec = self.read("autonumber", "title: Pay", "A->>B: x", "B-->>A: y")
        self.assertEqual((spec["title"], [m["label"] for m in spec["messages"]]), ("Pay", ["1. x", "2. y"]))

    def test_looks_are_a_warning(self):
        self.messages("A->>B: x", "activate B", "deactivate B", warns=["2 styling lines"])

    def test_what_cannot_be_read_is_refused(self):
        for text in ("A->>B: x\nwhat is this", "alt a\nA->>B: x", "A->>B: x\nend", "A->>B: x\nelse b"):
            with self.subTest(text):
                self.refused(text)


class EntityRelations(Case):
    head = "erDiagram"

    def test_cardinality(self):
        for text, want in {
            "A ||--o{ B : has": "1:N has", "A ||--|{ B : has": "1:1..N has", "A }o--o{ B : has": "M:N has", "A |o--|| B : has": "0..1:1 has",
            "A ||--o{ B": "1:N", 'A ||--o{ B : ""': "1:N", "A only one to zero or more B : has": "1:N has", "A 1 to one or more B : has": "1:1..N has",
        }.items():
            with self.subTest(text):
                self.assertEqual([r["label"] for r in self.read(text)["relations"]], [want])
        self.assertTrue(self.read("A ||..o{ B : x")["relations"][0]["async"])  # non-identifying: dashed

    def test_entities(self):
        spec = self.read('p[Person] { int id PK }', 'p ||--o{ "Order Item" : has', 'c["Bank Account"]', "order-line", "E {", "}")
        self.assertEqual([(t["id"], t["name"]) for t in spec["tables"]],
                         [("p", "Person"), ("Order Item", "Order Item"), ("c", "Bank Account"), ("order-line", "order-line"), ("E", "E")])

    def test_columns(self):
        spec = self.read("A {", 'int id PK, FK "the } id"', "decimal(10, 2) total", "string email UK", "}", warns=["1 column comment"])
        self.assertEqual(spec["tables"][0]["columns"],
                         [{"name": "id", "type": "int", "pk": True, "fk": True}, {"name": "total", "type": "decimal(10, 2)"},
                          {"name": "email", "type": "string UK"}])

    def test_what_cannot_be_read_is_refused(self):
        for text in ("A ||-- B : x", "A {\nint\n}", "A {\nint id"):
            with self.subTest(text):
                self.refused(text)


class Kinds(unittest.TestCase):
    def test_kinds(self):
        for text, want in {"graph LR": "flow", "erDiagram": "schema", "pie title X": "pie", "hello": None, "": None,
                           "---\ntitle: x\n---\nsequenceDiagram": "seq"}.items():
            self.assertEqual(_mermaid_kind(text), want, text)

    def test_front_matter(self):
        spec = _mermaid_spec('---\ntitle: "C# one"\nfit: Column # where\n---\nflowchart TD\nA --> B')
        self.assertEqual((spec["title"], spec["size"]), ("C# one", {"fit": "column"}))
        self.assertIn("fit", _mermaid_spec("---\nfit: wall\n---\nflowchart TD\nA --> B")["_errors"][0]["msg"])


class State(Case):
    head = "stateDiagram-v2"

    def test_states_become_a_flow(self):
        spec = self.read("[*] --> Idle", "Idle --> Busy : job", "Busy : working", "state Ok <<choice>>", "Busy --> Ok", "Ok --> [*] : yes", "Ok --> Idle : no")
        self.assertEqual(edges(spec), ["start>Idle", "Idle>Busy job", "Busy>Ok", "Ok>end yes", "Ok>Idle no"])
        self.assertEqual({n["id"]: n.get("shape", "rect") for n in spec["nodes"]},
                         {"start": "oval", "Idle": "rect", "Busy": "rect", "Ok": "diamond", "end": "oval"})
        self.assertEqual(spec["nodes"][2]["name"], "working")

    def test_a_composite_state_is_a_group_with_its_own_start(self):
        spec = self.read('state "In work" as W {', "[*] --> A", "state Deep {", "B", "}", "}", "W --> C", warns=("subgraph",))
        self.assertEqual([(g["id"], g["name"], g.get("parent")) for g in spec["groups"]], [("W", "In work", None), ("Deep", "Deep", "W")])
        self.assertEqual({n["id"]: n.get("group") for n in spec["nodes"]}, {"W.start": "W", "A": "W", "B": "Deep", "C": None})

    def test_what_cannot_be_read_is_refused(self):
        self.assertIn("never closed", self.refused("state A {", "B --> C"))
        self.assertIn("cannot read", self.refused("A ==> B"))


class Charts(unittest.TestCase):
    def test_a_mindmap_follows_its_indents(self):
        body, ext, *_ = chart("mindmap\n  root((Launch))\n    Product\n      Beta\n    [Press kit]\n", "mindmap")
        self.assertEqual((ext, json.loads(body)["title"]), (".json", "Launch"))
        self.assertEqual([(n["name"], n.get("parent")) for n in json.loads(body)["nodes"]],
                         [("Launch", None), ("Product", "n1"), ("Beta", "n2"), ("Press kit", "n1")])
        with self.assertRaises(SpecError):
            chart("mindmap\n  a\n  b\n", "mindmap")

    def test_a_pie_and_a_journey(self):
        body, ext, title, _ = chart('pie title Time\n "Code, mostly" : 20\n "Rest" : 8.5\n', "pie")
        self.assertEqual((body, ext, title), ('cat,val\n"Code, mostly",20\nRest,8.5\n', ".csv", "Time"))
        body, *_, said = chart("journey\n title Buy\n section Find\n Search: 3: Me\n", "journey")
        self.assertEqual(json.loads(body)["stages"], [{"name": "Search", "score": 3.0, "note": "Me"}])
        self.assertEqual(len(said), 1)
        with self.assertRaises(SpecError):
            chart("pie\n Code = 3\n", "pie")


if __name__ == "__main__":
    unittest.main()
