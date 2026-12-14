export async function later(): Promise<string> {
  const { button } = await import("./ui/Button");
  return button("later");
}
