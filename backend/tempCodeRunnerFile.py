
try:
    img_data = app.get_graph().draw_mermaid_png()
    img = Image(img_data)
    with open("builder_graph.png", "wb") as f:
        f.write(img_data)
    print("builder graph saved to builder_graph.png")
except Exception as e:
    print(f"[Notice] Could not render builder_graph.png via mermaid.ink: {e}")