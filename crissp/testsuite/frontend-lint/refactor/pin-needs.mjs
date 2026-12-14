// crissp (E11-F10-05): what a component or hook needs around it in a test, from the hooks it calls: a router, a
// query client, a store or a context's provider, each a wrapper; React's own hooks need nothing.
//
//   needs(shape, ctx)   {wrappers: [{open, close, why}], before: [lines], checks: [what to check]}
//                       ctx: {imports (an Imports), values (a Values), from (the import specifier of a module the
//                       source imports), source (the import specifier of the source itself), router (its package)}

const REACT = new Set([
  "useState", "useEffect", "useLayoutEffect", "useInsertionEffect", "useMemo", "useCallback", "useRef", "useReducer",
  "useId", "useTransition", "useDeferredValue", "useImperativeHandle", "useSyncExternalStore", "useDebugValue",
  "useOptimistic", "useActionState", "useFormStatus",
]);
const ROUTER = new Set(["useNavigate", "useLocation", "useParams", "useSearchParams", "useHref", "useMatch", "useNavigation"]);
const QUERY = new Set(["useQuery", "useMutation", "useQueryClient", "useInfiniteQuery", "useSuspenseQuery", "useQueries", "useIsFetching"]);
const STORE = new Set(["useSelector", "useDispatch", "useStore"]);

function router(found, ctx) {
  ctx.imports.add(ctx.router, "MemoryRouter");
  return { open: "<MemoryRouter>", close: "</MemoryRouter>", why: `MemoryRouter (${found.hook})` };
}

function queryClient(found, ctx) {
  ctx.imports.add("@tanstack/react-query", "QueryClient");
  ctx.imports.add("@tanstack/react-query", "QueryClientProvider");
  return {
    open: "<QueryClientProvider client={new QueryClient()}>",
    close: "</QueryClientProvider>",
    why: `QueryClientProvider (${found.hook}); mock its fetch at the edge`,
  };
}

function store(found, ctx) {
  ctx.imports.add("react-redux", "Provider");
  const id = ctx.values.placeholder("store", `the store ${found.hook} reads`);
  return { open: `<Provider store={${id}}>`, close: "</Provider>", why: `Provider (${found.hook})` };
}

function context(found, ctx, shape) {
  const name = found.arg;
  if (!name || !/^[A-Za-z_$][\w$]*$/.test(name)) {
    return null;
  }
  const module = shape.imports[name];
  ctx.imports.add(module ? ctx.from(module) : ctx.source, name);
  const short = name.replace(/Context$/, "") || "value";
  const id = ctx.values.placeholder(short[0].toLowerCase() + short.slice(1), `the value ${name} provides`);
  return { open: `<${name}.Provider value={${id}}>`, close: `</${name}.Provider>`, why: `${name}.Provider (useContext)` };
}

const WRAPPERS = [
  [ROUTER, "router", router],
  [QUERY, "query", queryClient],
  [STORE, "store", store],
];

function wrapperOf(found, ctx, shape) {
  if (found.hook === "useContext") {
    return { key: `context:${found.arg}`, make: () => context(found, ctx, shape) };
  }
  const hit = WRAPPERS.find(([hooks]) => hooks.has(found.hook));
  return hit ? { key: hit[1], make: () => hit[2](found, ctx) } : null;
}

export function needs(shape, ctx) {
  const done = new Map();
  const checks = [];
  for (const found of shape.hooks) {
    const wrapper = wrapperOf(found, ctx, shape);
    if (wrapper && !done.has(wrapper.key)) {
      done.set(wrapper.key, wrapper.make());
    }
    const known = wrapper || REACT.has(found.hook) || found.hook === shape.name;
    if (!known && !checks.some((c) => c.startsWith(found.hook))) {
      checks.push(`${found.hook} (${shape.imports[found.hook] ?? "this file"}): may need a provider, or a mock at an edge`);
    }
  }
  const wrappers = [...done.values()].filter(Boolean);
  return { wrappers, checks: [...wrappers.map((w) => `wrapped in ${w.why}`), ...checks] };
}
