import { useAuth } from "../auth";

it("is a guest", () => expect(useAuth().user).toBe("guest"));
