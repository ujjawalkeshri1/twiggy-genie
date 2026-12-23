import { useNavigate, useRouterState } from "@tanstack/react-router";
import { toast } from "sonner";
import { errorMessage } from "@/lib/api";
import { useAddToCart, useCart, useRemoveItem, useUpdateQuantity } from "@/lib/queries";
import { useSession } from "@/lib/session";

/** Cart operations with consistent feedback. Every rule is enforced by the server; errors are shown as-is. */
export function useCartActions() {
  const { isAuthenticated } = useSession();
  const navigate = useNavigate();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const cart = useCart();
  const add = useAddToCart();
  const update = useUpdateQuantity();
  const remove = useRemoveItem();

  const quantityOf = (dishId: string) =>
    cart.data?.items.find((item) => item.dish_id === dishId)?.quantity ?? 0;

  const requireSignIn = () => {
    if (isAuthenticated) return true;
    toast("Sign in to start an order", {
      description: "Your cart, diet and allergen settings are saved to your account.",
      action: {
        label: "Sign in",
        onClick: () => void navigate({ to: "/login", search: { redirect: pathname } }),
      },
    });
    return false;
  };

  const addDish = (dishId: string, name: string, quantity = 1) => {
    if (!requireSignIn()) return;
    add.mutate(
      { dishId, quantity },
      {
        onSuccess: () => toast.success(`${name} added to your cart`),
        onError: (error) =>
          toast.error(`Couldn't add ${name}`, { description: friendly(errorMessage(error)) }),
      },
    );
  };

  const setQuantity = (dishId: string, name: string, quantity: number) => {
    if (quantity <= 0) {
      remove.mutate(
        { dishId },
        {
          onError: (error) =>
            toast.error(`Couldn't remove ${name}`, { description: errorMessage(error) }),
        },
      );
      return;
    }
    update.mutate(
      { dishId, quantity },
      {
        onError: (error) =>
          toast.error("Couldn't change the quantity", {
            description: friendly(errorMessage(error)),
          }),
      },
    );
  };

  return {
    cart: cart.data,
    quantityOf,
    addDish,
    setQuantity,
    removeDish: (dishId: string, name: string) => setQuantity(dishId, name, 0),
    busy: add.isPending || update.isPending || remove.isPending,
    pendingDishId: add.isPending
      ? add.variables?.dishId
      : update.isPending
        ? update.variables?.dishId
        : remove.variables?.dishId,
  };
}

function friendly(message: string): string {
  if (message.includes("incompatible restaurant")) {
    return "Your cart already has dishes from another restaurant. Empty it to order from this one.";
  }
  if (message.includes("dietary preference"))
    return "This dish doesn't fit the diet in your profile.";
  if (message.includes("Restaurant is closed"))
    return "This restaurant is closed and can't take orders right now.";
  return message;
}
