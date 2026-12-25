import { redirect } from "next/navigation";

/** 旧网址，历次记录已经并入首页。 */
export default function Page() {
  redirect("/sentiment");
}
