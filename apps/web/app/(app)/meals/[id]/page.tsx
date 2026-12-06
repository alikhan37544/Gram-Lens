import type { Metadata } from "next";
import { MealReview } from "./MealReview";

export const metadata: Metadata = {
  title: "Review meal",
};

export default async function MealPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <MealReview mealId={id} />;
}
