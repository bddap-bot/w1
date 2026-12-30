"""Write a generic 3MF and add slot mappings for Bambu Studio."""

import zipfile
from xml.etree import ElementTree as et

import lib3mf


def add(el, tag, **kwargs):
    return et.SubElement(el, tag, {k: str(v) for k, v in kwargs.items()})


def xml(el):
    return et.tostring(el, encoding="UTF-8", xml_declaration=True)


def write_3mf(path, solids, names, colors, *, title="W1 Rev C", bed="back"):
    model = et.Element(
        "model",
        {
            "unit": "millimeter",
            "xmlns": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02",
            "xml:lang": "en-US",
        },
    )
    add(model, "metadata", name="Title").text = f"{title} - 1 to 1 appearance study"
    add(
        model, "metadata", name="Description"
    ).text = f"Import as a single object with four material parts. Place flat {bed} on the bed. No printer profile."
    res = add(model, "resources")
    materials = add(res, "basematerials", id=1)
    for n, col in zip(names, colors):
        add(materials, "base", name=n, displaycolor=col + "FF")
    assembly = et.Element("config")
    ao = add(assembly, "object", id=6)
    add(ao, "metadata", key="name", value=title)
    add(ao, "metadata", key="extruder", value=1)
    for i in range(4):
        child = add(res, "object", id=i + 2, type="model", name=names[i], pid=1, pindex=i)
        me = add(child, "mesh")
        v = add(me, "vertices")
        f = add(me, "triangles")
        arr = solids[i].to_mesh()
        for x, y, z in arr.vert_properties[:, :3]:
            add(v, "vertex", x=f"{x:.7f}", y=f"{y:.7f}", z=f"{z:.7f}")
        for a, b, c in arr.tri_verts:
            add(f, "triangle", v1=a, v2=b, v3=c)
        prt = add(ao, "part", id=i + 2, subtype="normal_part")
        add(prt, "metadata", key="name", value=names[i])
        add(prt, "metadata", key="extruder", value=i + 1)
    a = add(res, "object", id=6, type="model", name=title)
    c = add(a, "components")
    for i in range(4):
        add(c, "component", objectid=i + 2)
    add(add(model, "build"), "item", objectid=6, transform="1 0 0 0 1 0 0 0 1 50 50 0")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            """<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/><Default Extension="config" ContentType="application/xml"/></Types>""",
        )
        z.writestr(
            "_rels/.rels",
            """<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>""",
        )
        z.writestr("3D/3dmodel.model", xml(model))
        z.writestr("Metadata/model_settings.config", xml(assembly))
    lib = lib3mf.get_wrapper()
    model = lib.CreateModel()
    reader = model.QueryReader("3mf")
    reader.SetStrictModeActive(True)
    reader.ReadFromFile(path)
    assert reader.GetWarningCount() == 0 and model.GetBuildItems().Count() == 1
    print("Warnings:", reader.GetWarningCount(), "Build items:", model.GetBuildItems().Count())
    it = model.GetMeshObjects()
    while it.MoveNext():
        o = it.GetCurrentMeshObject()
        assert o.IsManifoldAndOriented()
        print(o.GetName(), o.IsManifoldAndOriented(), o.GetTriangleCount())
