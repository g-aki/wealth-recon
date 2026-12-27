import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CreateFirstUserOnboarding from "./CreateFirstUserOnboarding";

describe("CreateFirstUserOnboarding", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("submits new user and invokes onUserCreated with created id", async () => {
    const onUserCreated = vi.fn().mockResolvedValue(undefined);
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({ user: { id: 7, name: "Priya", slug: "priya" } }),
        { status: 200 }
      )
    );

    render(<CreateFirstUserOnboarding onUserCreated={onUserCreated} />);

    const submit = screen.getByRole("button", { name: /create user & continue/i });
    expect(submit).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/portfolio name/i), {
      target: { value: "Priya" },
    });
    expect(submit).toBeEnabled();

    fireEvent.click(submit);

    await waitFor(() => expect(onUserCreated).toHaveBeenCalledWith(7));
    expect(fetchSpy).toHaveBeenCalledWith(
      "/api/users",
      expect.objectContaining({ method: "POST" })
    );
  });

  it("displays API error detail if user creation fails", async () => {
    const onUserCreated = vi.fn();
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "User 'Priya' already exists" }), {
        status: 409,
      })
    );

    render(<CreateFirstUserOnboarding onUserCreated={onUserCreated} />);
    fireEvent.change(screen.getByLabelText(/portfolio name/i), {
      target: { value: "Priya" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create user & continue/i }));

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("User 'Priya' already exists")
    );
    expect(onUserCreated).not.toHaveBeenCalled();
  });
});
