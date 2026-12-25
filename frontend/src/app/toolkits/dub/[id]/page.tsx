import { DubDetail } from "@/components/toolkits/dub-detail";

type Props = { params: Promise<{ id: string }> };

export default async function DubVideoPage({ params }: Props) {
  return <DubDetail id={(await params).id} />;
}
