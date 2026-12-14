// a component with nothing to find by role, label or text: only a test id and a class
export function Tile({ onPick }: { onPick: () => void }) {
  return <div data-testid="tile" className="tile" onClick={onPick} />;
}
