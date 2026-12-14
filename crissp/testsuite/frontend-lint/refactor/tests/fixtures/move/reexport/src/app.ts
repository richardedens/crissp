import type { Label } from "@ui/Button";
import { button } from "@/ui/Button";
import * as ui from "./ui";

export const app = (label: Label): string => button(label) + ui.button(label);
