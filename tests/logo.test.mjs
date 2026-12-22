import test from 'node:test';
import assert from 'node:assert/strict';
import { MeshStandardMaterial } from '../web/vendor/three.module.js';
import { makeKernel } from '../web/kernel-geometry.js';

test('popcorn mesh is a bounded continuous nonempty surface with finite normals', () => {
 const mesh=makeKernel(new MeshStandardMaterial(),3,30);
 assert.ok(mesh.geometry.drawRange.count>1000);
 const count=mesh.geometry.attributes.position.count;
 for(const field of ['position','normal']) {
  const attr=mesh.geometry.attributes[field];
  for(let i=0;i<Math.min(count,3000);i++) for(let c=0;c<3;c++) assert.ok(Number.isFinite(attr.array[i*3+c]));
 }
 assert.equal(mesh.castShadow,true);assert.equal(mesh.receiveShadow,true);
 for(const value of mesh.geometry.attributes.position.array) assert.ok(Math.abs(value)<1.1);
});
test('seeded kernels differ without requiring any external model or image', () => {
 const material=new MeshStandardMaterial();const a=makeKernel(material,1,24);const b=makeKernel(material,6,24);
 assert.notDeepEqual(a.geometry.attributes.position.array,b.geometry.attributes.position.array);
});
