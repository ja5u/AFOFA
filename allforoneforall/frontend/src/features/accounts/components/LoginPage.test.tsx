import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import "@testing-library/jest-dom/vitest";
import { LoginPage } from "./LoginPage";

vi.mock("./ProductContainerShipCanvas", () => ({ ProductContainerShipCanvas: () => null }));
vi.mock("../../product-graph/components/StreetFlyingPapers", () => ({ StreetFlyingPapers: () => null }));
vi.mock("../../search/components/SpotlightParticleField", () => ({ SpotlightParticleField: () => null }));
vi.mock("gsap", () => ({ default: { context: () => ({ revert() {} }) } }));

afterEach(cleanup);

function setup() {
  const onLogin = vi.fn().mockResolvedValue(undefined);
  const guest = vi.fn().mockResolvedValue(undefined);
  render(<LoginPage apiHealth="online" defaultEmail="" onBackHome={vi.fn()}
    onLogin={onLogin} onContinueAsGuest={guest} />);
  return { user: userEvent.setup(), onLogin, guest };
}

it("accepts temporary usernames and reports rejected credentials", async () => {
  const { user, onLogin } = setup();
  onLogin.mockRejectedValueOnce(new Error("Credentials expired"));
  await user.type(screen.getByLabelText(/Email or temporary username/), "guest-demo");
  await user.type(screen.getByPlaceholderText("Enter password"), "sample");
  await user.click(screen.getByRole("button", { name: /Sign In/i }));
  expect(onLogin).toHaveBeenCalledWith(expect.objectContaining({ email: "guest-demo" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Credentials expired");
});

it("blocks a short registration password before sending it", async () => {
  const { user, onLogin } = setup();
  await user.click(screen.getByRole("tab", { name: "Create account" }));
  await user.type(screen.getByLabelText("Full name"), "Example Member");
  await user.type(screen.getByLabelText("Email address"), "member@example.org");
  await user.type(screen.getByPlaceholderText("Enter password"), "short");
  await user.click(screen.getByRole("button", { name: /Create Account/i }));
  expect(await screen.findByRole("alert")).toHaveTextContent("8 characters");
  expect(onLogin).not.toHaveBeenCalled();
});

it("prevents duplicate requests while creating a guest", async () => {
  const { user, guest } = setup();
  guest.mockReturnValue(new Promise(() => {}));
  const button = screen.getByRole("button", { name: /Create temporary account/ });
  await user.dblClick(button);
  expect(guest).toHaveBeenCalledTimes(1);
  expect(button).toBeDisabled();
});
