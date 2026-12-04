import { describe, expect, it, vi } from "vitest";
import * as THREE from "three";
import { releaseMaterial } from "../pages/SaadaModelViewer";

describe("releaseMaterial", () => {
  it("disposes every texture of the material, then the material", () => {
    const map = new THREE.Texture(), normalMap = new THREE.Texture();
    const material = new THREE.MeshStandardMaterial({ map, normalMap });
    const spies = [vi.spyOn(map, "dispose"), vi.spyOn(normalMap, "dispose"), vi.spyOn(material, "dispose")];
    releaseMaterial(material);
    for (const spy of spies) expect(spy).toHaveBeenCalledOnce();
  });

  it("works on a material without texture", () => {
    const material = new THREE.MeshBasicMaterial();
    const spy = vi.spyOn(material, "dispose");
    releaseMaterial(material);
    expect(spy).toHaveBeenCalledOnce();
  });
});
