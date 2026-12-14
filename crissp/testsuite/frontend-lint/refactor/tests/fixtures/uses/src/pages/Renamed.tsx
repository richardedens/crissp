import { Card as Tile } from "@/ui";

const shared = { title: "Spread", onOpen: () => undefined };

export function Renamed() {
  return <Tile {...shared} />;
}
