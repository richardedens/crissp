import { useContext } from "react";
import { useNavigate } from "react-router-dom";
import { ThemeContext } from "./ThemeContext";

type Props = {
  title: string;
  label: string;
  count: number;
  owner: { name: string };
  onSave: () => void;
  onCancel?: () => void;
};

export function SaveBar({ title, label, count, owner, onSave, onCancel }: Props) {
  const theme = useContext(ThemeContext);
  const navigate = useNavigate();
  return (
    <section className={theme}>
      <h2>{title}</h2>
      <label>
        Note
        <input onChange={() => navigate("/draft")} />
      </label>
      <p>Saved {count} times by {owner.name}</p>
      <button onClick={onSave}>{label}</button>
      {onCancel ? <span>cancel with Escape</span> : null}
    </section>
  );
}
