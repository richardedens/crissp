import { useQuery } from "@tanstack/react-query";
import { useAuth } from "./auth";

function Greeting({ name, onClose, mood = "glad" }) {
  const { user } = useAuth();
  const { data } = useQuery({ queryKey: ["visits"], queryFn: () => 3 });
  return (
    <div>
      <h1>Hello {name}</h1>
      <input aria-label="Reply" placeholder="Say something" />
      <button onClick={() => onClose(mood)}>Close</button>
      <p>{user} visited {data}</p>
    </div>
  );
}

export default Greeting;
