import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "./App";
import { AuthProvider } from "./auth/AuthContext";
import { I18nProvider } from "./i18n";

function renderAt(path: string) {
  return render(
    <I18nProvider>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <App />
        </AuthProvider>
      </MemoryRouter>
    </I18nProvider>,
  );
}

describe("routing", () => {
  beforeEach(() => {
    localStorage.clear();
    // No session: refresh fails.
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 401 })));
    HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
      this.open = false;
    };
  });

  it("shows the landing page to signed-out visitors", async () => {
    renderAt("/");
    expect(await screen.findByRole("heading", { name: "A private space between therapy sessions" })).toBeInTheDocument();
  });

  it("sends signed-out visitors from a portal to sign in", async () => {
    renderAt("/client/journal");
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
  });

  it("renders the public help page with crisis numbers", async () => {
    renderAt("/help");
    expect(await screen.findByRole("heading", { name: "Help & support" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "112" }).length).toBeGreaterThan(0);
  });
});
