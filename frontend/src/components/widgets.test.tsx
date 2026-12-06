import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import type { Visibility } from "../api/types";
import { I18nProvider } from "../i18n";
import { SafetyResources, SharedBadge, VisibilityPicker } from "./widgets";

function Picker({ initial = "inherit" as Visibility, defaultShared = false }) {
  const [v, setV] = useState<Visibility>(initial);
  return (
    <>
      <VisibilityPicker value={v} onChange={setV} defaultShared={defaultShared} connected />
      <output>{v}</output>
    </>
  );
}

const wrap = (ui: React.ReactNode) => render(<I18nProvider>{ui}</I18nProvider>);

beforeEach(() => localStorage.clear());

describe("VisibilityPicker", () => {
  it("shows what the default means and lets the user override it", () => {
    wrap(<Picker defaultShared={false} />);
    expect(screen.getByLabelText(/Use my default \(Only me\)/)).toBeChecked();
    fireEvent.click(screen.getByLabelText(/Share with my therapist/));
    expect(screen.getByText("shared", { selector: "output" })).toBeInTheDocument();
  });

  it("describes a shared default", () => {
    wrap(<Picker defaultShared />);
    expect(screen.getByLabelText(/Use my default \(Share with my therapist\)/)).toBeChecked();
  });
});

describe("SharedBadge", () => {
  it("labels shared and private items", () => {
    wrap(
      <>
        <SharedBadge shared />
        <SharedBadge shared={false} />
      </>,
    );
    expect(screen.getByText(/Shared/)).toBeInTheDocument();
    expect(screen.getByText(/Private/)).toBeInTheDocument();
  });
});

describe("SafetyResources", () => {
  it("lists Tele-MANAS and emergency numbers as tappable links", () => {
    wrap(<SafetyResources />);
    expect(screen.getByRole("link", { name: "14416" })).toHaveAttribute("href", "tel:14416");
    expect(screen.getByRole("link", { name: "1-800-891-4416" })).toHaveAttribute("href", "tel:18008914416");
    expect(screen.getByRole("link", { name: "112" })).toHaveAttribute("href", "tel:112");
  });

  it("is translated into Hindi", () => {
    localStorage.setItem("tether.lang", "hi");
    wrap(<SafetyResources compact />);
    expect(screen.getByText("अगर आपको अभी मदद चाहिए")).toBeInTheDocument();
  });
});
