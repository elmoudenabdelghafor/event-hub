import { Navigate, useLocation, useParams } from "react-router-dom";
import { useAccount, Back, Wait } from "./shared";
import { Checkout, Wallet, OrderPage } from "./buyer";
import { Organizer, Administration } from "./manage";
export { Account } from "./shared";

export function PrivatePage() {
  const { token, user } = useAccount();
  const { pathname } = useLocation();
  const { id } = useParams();
  if (!token)
    return (
      <Navigate replace to={"/login?next=" + encodeURIComponent(pathname)} />
    );
  if (!user) return <Wait />;
  const attendee = user.role === "attendee";
  const screen = id ? (
    !attendee ? (
      <section className="empty">
        <h2>Sign in as an attendee to book tickets.</h2>
      </section>
    ) : pathname.startsWith("/checkout/") ? (
      <Checkout id={id} />
    ) : (
      <OrderPage id={id} />
    )
  ) : attendee ? (
    <Wallet />
  ) : user.role === "platform_admin" ? (
    <Administration />
  ) : (
    <Organizer />
  );
  return (
    <main className="wrap workspace">
      <Back home={!id || pathname.startsWith("/checkout/")} />
      {screen}
    </main>
  );
}
