import type { Route } from "./+types/cookies";
import { LegalPage } from "../components/legal/LegalPage";
export const meta: Route.MetaFunction = () => [{ title: "Cookie Policy | DukaOS" }];
export default function Cookies() { return <LegalPage document="cookies" />; }
