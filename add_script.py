
p="/workspace/project/46f8fa06c9da45968718351458471c11/voz/index.html"
s=open(p,encoding="utf-8").read()
old = '''</style></head><body>'''
new = '''</style>
<script src="/oido_gpu.js"></script>
</head><body>'''
assert old in s
s=s.replace(old,new,1)
open(p,"w",encoding="utf-8").write(s)
print("script cargado")
