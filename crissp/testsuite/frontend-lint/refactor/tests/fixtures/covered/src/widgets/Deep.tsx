// reached by a test only through two other modules: a barrel (export *) and the component that renders it
export function Deep() {
  return <b>two modules away from its test</b>;
}
