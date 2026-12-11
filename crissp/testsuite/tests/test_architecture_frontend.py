"""E11-F7-02: the frontend map (lib/arch_lexer.py, lib/arch_frontend.py, lib/arch_routes.py, lib/arch_calls.py): the
TypeScript/React modules and their imports, the components each renders, the routes (screens) and the API calls with
method and path, read by crissp's own tokenizer (no TypeScript compiler). On a small seeded React app in tmp_path."""

import importlib.util
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", LIB / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


arch_lexer = load("arch_lexer")
arch_frontend = load("arch_frontend")

SRC = "app/frontend/src/"
APP = {
    "main.tsx": """
import React from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import ItemsPage from "./pages/ItemsPage";
import { ItemPage as One } from "@/pages/ItemPage";
import Layout from "./components/Layout";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<ItemsPage />} />
        <Route path="items/:id" element={<One />} />
      </Route>
    </Routes>
  </BrowserRouter>
);
""",
    "admin.tsx": """
import { createBrowserRouter } from "react-router-dom";
import * as Admin from "./pages/Admin";
import { UsersPage } from "./pages/Admin";

export const router = createBrowserRouter([
  {
    path: "/admin",
    element: <Admin.AdminPage />,
    loader: async () => { return null; },
    children: [
      { index: true, element: <Admin.AdminHome /> },
      { path: "users", Component: UsersPage },
    ],
  },
]);
""",
    "pages/ItemsPage.tsx": """
import { ItemList } from "../components/ItemList";
import { useItems } from "../hooks/useItems";

export default function ItemsPage() {
  const items = useItems();
  return (
    <main>
      {/* the list */}
      <h1>Don't wait: {items.length} items</h1>
      <ItemList items={items} />
    </main>
  );
}
""",
    "pages/ItemPage.tsx": """
import { useParams } from "react-router-dom";

export function ItemPage() {
  const { id } = useParams();
  const load = () => fetch(`/api/items/${id}`).then((r) => r.json());
  const review = (body: string) => fetch("/api/reviews", { method: "POST", body });
  return <button onClick={() => review("ok")}>Review {id}</button>;
}
""",
    "pages/Admin.tsx": """
export const AdminPage = () => <div />;
export const AdminHome = () => <p>home</p>;
export function UsersPage() { return <p>users</p>; }
""",
    "components/ItemList.tsx": """
import { useState } from "react";
import Button from "./Button";
import type { Item } from "../types";

function ItemRow({ item }: { item: Item }) {
  return <li>{item.name}</li>;
}

export function ItemList({ items }: { items: Item[] }) {
  const [open, setOpen] = useState<Item[]>([]);
  const ratio = items.length / 2;
  const digits = /\\d+\\//g.test(String(ratio));
  return (
    <ul className="list">
      {items.map((item) => <ItemRow key={item.id} item={item} />)}
      {digits ? <Button label='more' /> : null}
    </ul>
  );
}
""",
    "components/Button.jsx": "export default function Button({ label }) { return <button>{label}</button>; }\n",
    "components/Layout.tsx": """
import { Outlet } from "react-router-dom";
import { ItemsPage } from "../pages/ItemsPage";

export default function Layout() {
  return <><nav>crissp</nav><Outlet /></>;
}
""",
    "hooks/useItems.ts": """
import { listItems } from "../api/client";

export const useItems = <T,>(): T[] => {
  const cast = <T>listItems;
  return [] as T[];
};
""",
    "api/client.ts": """
import type { Item } from "../types";
const BASE = "/api";

async function request(method: string, path: string, body?: unknown) {
  const res = await fetch(`${BASE}${path}`, { method, body: JSON.stringify(body) });
  return res.json();
}

export const listItems = () => request("GET", "/items");
export const tagItem = (id: number) => request("PUT", `/items/${id}/tags`);
export function cancelOrder(id: number) {
  return request("DELETE", "/orders/" + id);
}
export const anything = (where: string) => request(where, "/items");
""",
    "api/legacy.js": """
import axios from "axios";
const lazy = () => import("./client");
const old = require("./client");
export * from "./client";
export { tagItem as tag } from "./client";
export const health = () => axios.get("/health");
export const all = () => axios.get(`${import.meta.env.VITE_API}/api/items`);
export const odd = () => axios.get(somewhere);
export const map = new Map().get("key");
""",
    "types.ts": "export type Item = { id: number; name: string };\n",
    "__tests__/ItemsPage.test.tsx": "import ItemsPage from '../pages/ItemsPage';\n",
    "node_modules/x/index.js": "import y from 'y';\n",
}


def seed(root: Path, files: dict, base=SRC) -> Path:
    for rel, text in files.items():
        path = root / base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.lstrip("\n"))
    return root


def arch(**override):
    conf = {"backend": [], "frontend": ["app/frontend"], "tests": [], "layers": [], "exclude": []}
    return {**conf, **override}


@pytest.fixture
def app(tmp_path):
    return arch_frontend.frontend(seed(tmp_path, APP), arch())


def by_id(items):
    return {m["id"]: m for m in items}


def test_the_modules_with_their_layers_imports_and_what_they_render(app):
    modules = by_id(app["modules"])
    assert set(modules) == {
        SRC + p
        for p in (
            "main.tsx",
            "admin.tsx",
            "pages/ItemsPage.tsx",
            "pages/ItemPage.tsx",
            "pages/Admin.tsx",
            "components/ItemList.tsx",
            "components/Button.jsx",
            "components/Layout.tsx",
            "hooks/useItems.ts",
            "api/client.ts",
            "api/legacy.js",
            "types.ts",
        )
    }  # the tests and node_modules are no parts
    main = modules[SRC + "main.tsx"]
    assert main["language"] == "typescript" and main["layer"] == "other"
    assert main["imports"] == [SRC + "components/Layout.tsx", SRC + "pages/ItemPage.tsx", SRC + "pages/ItemsPage.tsx"]
    assert main["external"] == ["react", "react-dom", "react-router-dom"]
    assert main["renders"] == main["imports"]
    items = modules[SRC + "pages/ItemsPage.tsx"]
    assert items["layer"] == "screen" and items["renders"] == [SRC + "components/ItemList.tsx"]
    assert items["imports"] == [SRC + "components/ItemList.tsx", SRC + "hooks/useItems.ts"]
    assert items["functions"] == [{"name": "ItemsPage", "line": 4}]
    listing = modules[SRC + "components/ItemList.tsx"]
    assert listing["layer"] == "component" and listing["renders"] == [
        SRC + "components/Button.jsx"
    ]  # ItemRow is its own
    assert listing["imports"] == [SRC + "components/Button.jsx", SRC + "types.ts"]
    assert modules[SRC + "components/Button.jsx"]["language"] == "javascript"
    assert modules[SRC + "hooks/useItems.ts"]["layer"] == "hook"
    assert modules[SRC + "api/client.ts"]["layer"] == "api"
    assert modules[SRC + "api/legacy.js"]["imports"] == [SRC + "api/client.ts"]  # import(), require, export from
    assert modules[SRC + "admin.tsx"]["renders"] == [SRC + "pages/Admin.tsx"]


def test_the_routes_from_jsx_and_from_router_objects(app):
    routes = {r["path"]: r for r in app["routes"]}
    assert set(routes) == {"/", "/items/:id", "/admin", "/admin/users"}
    assert routes["/"]["component"] == "ItemsPage" and routes["/"]["screen"] == SRC + "pages/ItemsPage.tsx"
    assert routes["/items/:id"] == {
        "path": "/items/:id",
        "component": "One",
        "screen": SRC + "pages/ItemPage.tsx",
        "module": SRC + "main.tsx",
        "line": 14,
    }
    assert routes["/admin"]["component"] == "Admin.AdminHome" and routes["/admin"]["screen"] == SRC + "pages/Admin.tsx"
    assert routes["/admin/users"]["screen"] == SRC + "pages/Admin.tsx"
    assert by_id(app["modules"])[SRC + "pages/Admin.tsx"]["layer"] == "screen"


def test_the_api_calls_with_method_and_path(app):
    calls = sorted((c["module"].removeprefix(SRC), c["in"], c["method"], c["path"]) for c in app["calls"])
    assert calls == [
        ("api/client.ts", "anything", "ANY", "/api/items"),
        ("api/client.ts", "cancelOrder", "DELETE", "/api/orders/{}"),
        ("api/client.ts", "listItems", "GET", "/api/items"),
        ("api/client.ts", "tagItem", "PUT", "/api/items/{}/tags"),
        ("api/legacy.js", "all", "GET", "/api/items"),
        ("api/legacy.js", "health", "GET", "/health"),
        ("pages/ItemPage.tsx", "ItemPage", "GET", "/api/items/{}"),
        ("pages/ItemPage.tsx", "ItemPage", "POST", "/api/reviews"),
    ]
    assert all(c["line"] > 0 for c in app["calls"])


def test_layer_breaches_of_the_frontend(app):
    found = [(f["parts"], f["what"]) for f in app["findings"] if f["kind"] == "layer"]
    assert (
        [SRC + "components/Layout.tsx", SRC + "pages/ItemsPage.tsx"],
        "a component imports a screen: screens are built from components",
    ) in found
    assert (
        [SRC + "pages/ItemPage.tsx", "POST /api/reviews"],
        "a screen calls the backend itself: go through the API client",
    ) in found


def test_the_tokenizer_reads_strings_templates_regexes_comments_and_jsx():
    tokens = arch_lexer.tokens(
        'const a = "x\\"y"; // gone\nconst b = `t${c}`; /* gone */ const r = /a\\/[/]b/i; x = 4 / 2;\n'
        "const el = <A.B on={() => <C />} {...rest} flag>text {d}</A.B>;\n'open\n",
        jsx=True,
    )
    kinds = [(t.kind, t.value) for t in tokens]
    assert ("string", 'x\\"y') in kinds and ("template", "t${c}") in kinds and ("regex", "/a\\/[/]b/i") in kinds
    assert ("punct", "/") in kinds and ("number", "2") in kinds and ("name", "gone") not in kinds
    jsx = [t for t in tokens if t.kind == "jsx"]
    assert [t.value for t in jsx] == ["A.B", "C"] and jsx[0].attrs == {"on": ["C"], "flag": True}
    assert [t.value for t in tokens if t.kind == "jsxend"] == ["C", "A.B"]
    assert tokens[-1] == arch_lexer.Token("string", "open", 4, None)  # an unclosed string ends at the line
    assert [t.line for t in tokens if t.kind == "name" and t.value == "el"] == [3]


def test_the_tokenizer_without_jsx_and_at_the_end_of_broken_input():
    assert [t.kind for t in arch_lexer.tokens("const x = <T>y;", jsx=False)][3] == "punct"
    assert [t.kind for t in arch_lexer.tokens("x = <A b='c'>never closed", jsx=True)] == ["name", "punct", "jsx"]
    assert [t.value for t in arch_lexer.tokens("x = <A b={1", jsx=True)] == ["x", "=", "A", "{", "1"]
    assert [t.value for t in arch_lexer.tokens("x = <A>{a", jsx=True)] == ["x", "=", "A", "{", "a"]
    assert [t.value for t in arch_lexer.tokens("x = <A></B", jsx=True)] == ["x", "=", "A", "B"]
    assert [t.kind for t in arch_lexer.tokens("`open ${", jsx=True)] == ["template"]
    assert [t.kind for t in arch_lexer.tokens("x = /open", jsx=True)] == ["name", "punct", "regex"]
    assert [t.kind for t in arch_lexer.tokens("return <></>", jsx=True)] == ["name", "jsx", "jsxend"]


def test_a_frontend_folder_that_is_not_there_maps_nothing(tmp_path):
    found = arch_frontend.frontend(tmp_path, arch(frontend=["app/frontend"]))
    assert found == {"modules": [], "routes": [], "calls": [], "findings": []}


def test_imports_resolve_folders_with_an_index_and_leave_assets_out(tmp_path):
    seed(
        tmp_path, {"main.ts": "import a from './lib';\nimport b from './logo.svg';\nimport c from '@scope/pkg/sub';\n"}
    )
    seed(tmp_path, {"lib/index.ts": "export default 1;\n"})
    main = by_id(arch_frontend.frontend(tmp_path, arch())["modules"])[SRC + "main.ts"]
    assert main["imports"] == [SRC + "lib/index.ts"] and main["external"] == ["@scope/pkg"]


EDGE = {
    "api/edge.ts": """
const ROOT = `/v2`;
export const viaFunction = function (path: string) { return fetch(ROOT + path); };
export const typed = async (id: number): Promise<Response> => fetch(`/typed/${id}`);
export const notAFunction = (1 + 2);
export const withOptions = (opts: RequestInit) => fetch("/opts", opts);
export const unknownPath = (p: string) => viaFunction(p);
export const known = () => viaFunction("/known");
export const absolute = () => fetch("https://api.example.org/abs", { body, method: "PUT" });
export const tail = (a
""",
    "api/odd.ts": "import(name);\nexport default 1;\nexport { a }",
    "api/last.ts": "import",
    "api/end.ts": "export const empty =",
}


def test_calls_through_a_function_wrapper_a_segment_parameter_options_and_an_absolute_url(tmp_path):
    found = arch_frontend.frontend(seed(tmp_path, EDGE), arch())
    assert sorted((c["in"], c["method"], c["path"]) for c in found["calls"]) == [
        ("absolute", "PUT", "/abs"),
        ("known", "GET", "/v2/known"),  # through viaFunction; unknownPath(p) has no path to give
        ("typed", "GET", "/typed/{}"),  # its parameter fills a segment: the function is the call
        ("withOptions", "ANY", "/opts"),
    ]
    assert [m["imports"] for m in found["modules"]] == [[], [], [], []]


def test_the_tokenizer_at_the_start_with_escapes_generics_and_nested_braces():
    tokens = arch_lexer.tokens(
        "<A/>; /re/.test(s); `a\\`b`; const f = <T,>(x: T) => <B style={{color: 'red'}} />;", jsx=True
    )
    kinds = [(t.kind, t.value) for t in tokens]
    assert kinds[:2] == [("jsx", "A"), ("jsxend", "A")] and ("regex", "/re/") in kinds
    assert ("template", "a\\`b") in kinds and ("punct", "<") in kinds and ("name", "T") in kinds
    assert [t.attrs for t in tokens if t.kind == "jsx"] == [{}, {"style": []}]
    assert kinds[-2:] == [("jsxend", "B"), ("punct", ";")]
