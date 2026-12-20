import os, sys, pyarrow.fs as pafs, pyarrow.dataset as ds, pyarrow.compute as pc
proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
fs = pafs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=proxy, tls_ca_file_path=os.path.expanduser("~/.ccr/ca-bundle.crt"))
theme, typ, out = sys.argv[1], sys.argv[2], sys.argv[3]
xmin,ymin,xmax,ymax = -5.3560,37.4570,-5.3370,37.4700
d = ds.dataset(f"overturemaps-us-west-2/release/2026-12-16.0/theme={theme}/type={typ}/", filesystem=fs, format="parquet")
f = (pc.field("bbox","xmin") < xmax) & (pc.field("bbox","xmax") > xmin) & (pc.field("bbox","ymin") < ymax) & (pc.field("bbox","ymax") > ymin)
cols = [c for c in ["id","geometry","class","subtype","names","height","num_floors","road_surface"] if c in d.schema.names]
t = d.to_table(filter=f, columns=cols)
import pyarrow.parquet as pq
pq.write_table(t, out); print(t.num_rows)
