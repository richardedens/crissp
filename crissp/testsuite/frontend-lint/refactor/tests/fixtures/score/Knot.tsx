export function plain(a: number, b: number): number {
  return a + b;
}

export function Knot({ items, on }: { items: number[]; on: boolean }) {
  if (on) {
    for (const x of items) {
      if (x > 1 && on) {
        return (
          <div>
            <section>
              <p>
                <span>
                  <b>{x}</b>
                </span>
              </p>
            </section>
          </div>
        );
      }
    }
  }
  const doubled = items.map((x) => (x > 2 ? x * 2 : x));
  return <ul>{doubled.join(",")}</ul>;
}
