"""Convert the generated four-part print to a PrusaSlicer multivolume model."""

import sys
from xml.etree.ElementTree import fromstring as xml
from xml.sax.saxutils import quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

z = ZipFile(sys.argv[1])
doc = xml(z.read(next(f for f in z.namelist() if f.lower() == "3d/3dmodel.model")))
assert doc.get("unit", "millimeter") == "millimeter"
objs = {o.get("id"): o for o in doc.findall("{*}resources/{*}object")}
meshes = []


def collect(it, T):
    obj = objs[it.get("objectid")]
    tx = np.eye(4)
    if it.get("transform"):
        tx[:3, :] = np.array(it.get("transform").split(), float).reshape(4, 3).T
    tx = T @ tx
    for ch in obj.findall("{*}components/{*}component"):
        collect(ch, tx)
    for mesh in obj.findall("{*}mesh"):
        vs = np.array(
            [[v.get(k) for k in ("x", "y", "z")] for v in mesh.findall("{*}vertices/{*}vertex")],
            float,
        )
        fs = np.array(
            [
                [f.get(k) for k in ("v1", "v2", "v3")]
                for f in mesh.findall("{*}triangles/{*}triangle")
            ],
            int,
        )
        geom = vs @ tx[:3, :3].T + tx[:3, 3]
        name = obj.get("name", "Part " + obj.get("id"))
        meshes.append((geom, fs, name, int(obj.get("pindex", len(meshes))) + 1))


for b in doc.findall("{*}build/{*}item"):
    collect(b, np.eye(4))
assert len(meshes) == 4
cfg = '<config><object id="1" instances_count="1"><metadata type="object" key="name" value="W1"/>'
head = '<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:slic3rpe="http://schemas.slic3r.org/3mf/2017/06"><metadata name="slic3rpe:Version3mf">1</metadata><metadata name="Title">W1</metadata><metadata name="Application">PrusaSlicer-2.9.2</metadata><resources><object id="1" type="model"><mesh><vertices>'
ve = fa = ""
a = b = 0
for i, (v, f, name, num) in enumerate(meshes):
    print(name, num, len(v), len(f), v.min(axis=0), v.max(axis=0))
    ve += "".join('<vertex x="{:.9g}" y="{:.9g}" z="{:.9g}"/>'.format(*row) for row in v)
    fa += "".join('<triangle v1="{:d}" v2="{:d}" v3="{:d}"/>'.format(*(row + a)) for row in f)
    cfg += f'<volume firstid="{b}" lastid="{b + len(f) - 1}"><metadata type="volume" key="name" value={quoteattr(name)}/><metadata type="volume" key="volume_type" value="ModelPart"/><metadata type="volume" key="extruder" value="{num}"/></volume>'
    a += len(v)
    b += len(f)
cfg += "</object></config>"
data = (
    head
    + ve
    + "</vertices><triangles>"
    + fa
    + '</triangles></mesh></object></resources><build><item objectid="1"/></build></model>'
)
with ZipFile(sys.argv[2], "w", ZIP_DEFLATED) as zz:
    zz.writestr(
        "[Content_Types].xml",
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="application/xml"/></Types>',
    )
    zz.writestr(
        "_rels/.rels",
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
    )
    zz.writestr("3D/3dmodel.model", data)
    zz.writestr("Metadata/Slic3r_PE_model.config", cfg)
