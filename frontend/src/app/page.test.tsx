import { render, screen } from "@testing-library/react";

import Accueil from "./page";

describe("Accueil", () => {
  it("affiche le titre principal en français", () => {
    render(<Accueil />);
    expect(
      screen.getByRole("heading", { level: 1, name: "ESSIVIVI — Gestion" }),
    ).toBeInTheDocument();
  });
});
