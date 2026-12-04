import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { Annotations } from "../pages/AiPhotoViewer";
import type { Finding } from "../ai";

const finding = (id: number, extra: Partial<Finding> = {}): Finding => ({
  id, class_name: "crack", class_label: "Fissure", description_fr: "d", visual_location_fr: "l",
  bbox: { x: 0.1, y: 0.1, w: 0.2, h: 0.2 }, visual_cues: [], uncertainty: "low", origin: "model",
  review_status: "pending", original_class_name: null, reviewer_note: "", anomaly_id: null, reviewed_at: null, ...extra,
});

describe("Annotations", () => {
  it("draws one box per located, non-rejected finding, coloured by class", () => {
    const html = renderToStaticMarkup(<Annotations visible activeId={2} findings={[
      finding(1), finding(2, { class_name: "corrosion" }), finding(3, { bbox: null }), finding(4, { review_status: "rejected" })]} />);
    expect(html.match(/data-testid="ai-box"/g)).toHaveLength(2);
    expect(html).toContain("ai-box-active");
    expect(html).toContain("Corrosion");
    expect(html).toContain("left:10%");
  });
  it("renders nothing when annotations are hidden", () => {
    expect(renderToStaticMarkup(<Annotations visible={false} findings={[finding(1)]} />)).toBe("");
  });
});
