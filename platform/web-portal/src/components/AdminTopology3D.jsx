import { useEffect, useRef } from 'react'
import * as THREE from 'three'

function Topology3D({ services }) {
  const mountRef = useRef(null)
  useEffect(() => {
    const mount = mountRef.current
    if (!mount) return
    const width = Math.max(mount.clientWidth, 300)
    const height = 380
    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(50, width / height, 0.1, 1000)
    camera.position.set(0, 2, 13)
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true })
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 3))
    renderer.setSize(width, height)
    mount.appendChild(renderer.domElement)
    scene.add(new THREE.AmbientLight(0xffffff, 0.65))
    const point = new THREE.PointLight(0xd4a054, 1.5)
    point.position.set(5, 8, 8)
    scene.add(point)
    const group = new THREE.Group()
    scene.add(group)
    const list = services.length ? services.slice(0, 32) : [{ name: 'shopnoltd.dpdns.org', status: 'healthy' }, { name: 'gateway', status: 'healthy' }, { name: 'postgres', status: 'healthy' }]
    const radius = Math.max(4.5, Math.min(7, list.length * 0.18))
    list.forEach((svc, index) => {
      const angle = (index / Math.max(list.length, 1)) * Math.PI * 2
      const x = Math.cos(angle) * radius
      const z = Math.sin(angle) * radius
      const y = ((index % 5) - 2) * 0.75
      const status = String(svc.status || '').toLowerCase()
      const colorValue = status.includes('down') || status.includes('fail') ? 0xf85149 : status.includes('degrad') || status.includes('warn') ? 0xe3b341 : 0x3fb950
      const color = new THREE.Color(colorValue)
      const sphere = new THREE.Mesh(new THREE.SphereGeometry(status.includes('down') ? 0.24 : 0.34, 20, 20), new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.3, roughness: 0.4 }))
      sphere.position.set(x, y, z)
      group.add(sphere)
      const lineGeometry = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0), new THREE.Vector3(x, y, z)])
      group.add(new THREE.Line(lineGeometry, new THREE.LineBasicMaterial({ color: 0x2a3341, transparent: true, opacity: 0.55 })))
    })
    group.add(new THREE.Mesh(new THREE.SphereGeometry(0.55, 24, 24), new THREE.MeshStandardMaterial({ color: 0xd4a054, emissive: 0xd4a054, emissiveIntensity: 0.55 })))
    let frame = 0
    const animate = () => { group.rotation.y += 0.0018; renderer.render(scene, camera); frame = requestAnimationFrame(animate) }
    animate()
    const resize = () => { const w = Math.max(mount.clientWidth, 300); camera.aspect = w / height; camera.updateProjectionMatrix(); renderer.setSize(w, height) }
    window.addEventListener('resize', resize)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('resize', resize)
      scene.traverse((object) => { if (object.geometry) object.geometry.dispose(); if (object.material) Array.isArray(object.material) ? object.material.forEach((material) => material.dispose()) : object.material.dispose() })
      renderer.dispose()
      if (renderer.domElement.parentNode === mount) mount.removeChild(renderer.domElement)
    }
  }, [services])
  return <div ref={mountRef} style={{ width: '100%', height: 380, borderRadius: 10, overflow: 'hidden', background: 'radial-gradient(circle at center, rgba(212,160,84,0.07), transparent 55%)' }} />
}
