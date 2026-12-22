const TAMANO_MAXIMO_MB = 10;
const FORMATOS_PERMITIDOS = ['image/jpeg', 'image/png', 'image/webp'];
const CATEGORIAS = ['materiales', 'mano_obra', 'equipo', 'acabados', 'instalaciones', 'total_indirectos'];
const MURO = { ladrillo_6h: 'Ladrillo de 6 huecos', adobito: 'Ladrillo adobito' };
const CUBIERTA = { teja: 'Teja', calamina: 'Calamina', losa: 'Losa de hormigón' };

const $ = (id) => document.getElementById(id);
const fileInput = $('fileInput');
const dropZone = $('dropZone');
const vistaPrevia = $('vistaPrevia');
const textoDropZone = $('textoDropZone');
const boton = $('btnAnalizar');
const estado = $('estado');
const iconoCarga = $('iconoCarga');
const botonImprimir = $('btnImprimir');
const barras = {
    materiales: $('barraMateriales'),
    mano_obra: $('barraManoObra'),
    equipo: $('barraEquipo'),
    acabados: $('barraAcabados'),
    instalaciones: $('barraInstalaciones'),
    total_indirectos: $('barraIndirectos'),
};
const importes = {
    materiales: $('materiales'),
    mano_obra: $('manoObra'),
    equipo: $('equipo'),
    acabados: $('acabados'),
    instalaciones: $('instalaciones'),
    total_indirectos: $('indirectos'),
    total: $('total'),
    costo_m2: $('costoM2'),
};
const notas = ['totalUsd', 'indirectosDetalle', 'notaPrecios', 'notaAnalisis', 'jornales', 'avisoMercado', 'confianzaBaja'].map($);
const bloques = ['bloqueMedidas', 'bloqueConfianza', 'detallePartidas', 'detalle'].map($);
const listas = ['listaMedidas', 'listaAjustes', 'partidasCuerpo', 'detalleCuerpo'].map($);

const TEXTO_INICIAL = textoDropZone.textContent;

let imagen = null;
let analizando = false;

const numero = (valor, decimales = 2) => Number(valor).toLocaleString('es-BO', {
    minimumFractionDigits: decimales,
    maximumFractionDigits: decimales,
});
const metros = (valor) => numero(valor, valor % 1 ? 2 : 0);
const fechaLarga = (texto) => new Date(texto.length === 10 ? texto + 'T12:00:00' : texto.replace(' ', 'T'))
    .toLocaleDateString('es-BO', { day: 'numeric', month: 'long', year: 'numeric' });
const bolivianos = (valor) => 'Bs. ' + numero(valor);

function mostrarEstado(texto, tipo) {
    estado.textContent = texto;
    estado.className = 'estado' + (tipo ? ' ' + tipo : '');
}

function limpiarResultado() {
    for (const importe of Object.values(importes)) importe.textContent = 'Bs. --,--';
    $('dolar').textContent = 'Bs. --,--';
    $('area').textContent = '-- m²';
    $('tiempo').textContent = '-- Semanas';
    for (const nota of notas) {
        nota.textContent = '';
        nota.hidden = true;
    }
    for (const barra of Object.values(barras)) barra.style.width = '0';
    for (const id of ['confAlta', 'confMedia', 'confBaja']) $(id).style.width = '0';
    for (const lista of listas) lista.replaceChildren();
    for (const bloque of bloques) {
        bloque.hidden = true;
        bloque.open = false;
    }
    botonImprimir.hidden = true;
}

function bloquear(activo) {
    analizando = activo;
    boton.disabled = activo;
    fileInput.disabled = activo;
    dropZone.classList.toggle('bloqueada', activo);
    boton.textContent = activo ? 'Analizando…' : 'Analizar presupuesto';
}

function quitarImagen() {
    limpiarResultado();
    imagen = null;
    fileInput.value = '';
    if (vistaPrevia.src) URL.revokeObjectURL(vistaPrevia.src);
    vistaPrevia.removeAttribute('src');
    vistaPrevia.hidden = true;
    iconoCarga.removeAttribute('hidden');
    textoDropZone.textContent = TEXTO_INICIAL;
}

function seleccionarImagen(archivo) {
    if (!archivo || analizando) return;
    if (!FORMATOS_PERMITIDOS.includes(archivo.type)) {
        quitarImagen();
        mostrarEstado('Formato no soportado. Usa una imagen JPG, PNG o WEBP.', 'error');
        return;
    }
    if (archivo.size > TAMANO_MAXIMO_MB * 1024 * 1024) {
        quitarImagen();
        mostrarEstado(`La imagen supera el máximo de ${TAMANO_MAXIMO_MB} MB.`, 'error');
        return;
    }
    limpiarResultado();
    imagen = archivo;
    if (vistaPrevia.src) URL.revokeObjectURL(vistaPrevia.src);
    vistaPrevia.src = URL.createObjectURL(archivo);
    vistaPrevia.hidden = false;
    iconoCarga.setAttribute('hidden', '');
    textoDropZone.textContent = 'Haz clic o arrastra otra imagen para cambiarla';
    mostrarEstado('Imagen seleccionada: ' + archivo.name);
}

function escribir(elemento, texto) {
    elemento.textContent = texto;
    elemento.hidden = !texto;
}

function fila(cuerpo, celdas) {
    const tr = cuerpo.insertRow();
    for (const celda of celdas) {
        const td = tr.insertCell();
        if (celda instanceof Node) td.append(celda);
        else td.textContent = celda;
    }
    return tr;
}

function filaCategoria(cuerpo, texto) {
    const tr = cuerpo.insertRow();
    tr.className = 'fila-categoria';
    const td = tr.insertCell();
    td.colSpan = 4;
    td.textContent = texto;
}

function mostrarMedidas(datos) {
    const m = datos.medidas;
    const lista = $('listaMedidas');
    const valores = [
        ['Largo × ancho', `${metros(m.largo_m)} × ${metros(m.ancho_m)} m`],
        ['Superficie por planta', `${metros(m.area_planta_m2)} m²`],
        ['Plantas', m.plantas],
        ['Altura de muros', `${metros(m.altura_muros_m)} m`],
        ['Perímetro exterior', `${metros(m.perimetro_exterior_m)} m`],
        ['Muros interiores', `${metros(m.muros_interiores_m)} m`],
        ['Puertas ext. / int.', `${m.puertas_exteriores} / ${m.puertas_interiores}`],
        ['Ventanas', `${m.ventanas} (${metros(m.area_ventanas_m2)} m²)`],
        ['Dormitorios', m.dormitorios],
        ['Baños / cocinas', `${m.banos} / ${m.cocinas}`],
        ['Muros', MURO[m.tipo_muro] || m.tipo_muro],
        ['Cubierta', CUBIERTA[m.tipo_cubierta] || m.tipo_cubierta],
    ];
    for (const [nombre, valor] of valores) {
        const div = document.createElement('div');
        const dt = document.createElement('dt');
        const dd = document.createElement('dd');
        dt.textContent = nombre;
        dd.textContent = valor;
        div.append(dt, dd);
        lista.append(div);
    }
    const origen = m.fuente_medidas === 'cotas' ? 'Medidas tomadas de las cotas del plano' : 'Medidas estimadas por escala (no se leyeron cotas)';
    $('fuenteMedidas').textContent = origen + (m.cotas ? `: ${m.cotas}` : '.');
    for (const ajuste of datos.ajustes || []) {
        const li = document.createElement('li');
        li.textContent = ajuste;
        $('listaAjustes').append(li);
    }
    $('listaAjustes').hidden = !(datos.ajustes || []).length;
    $('bloqueMedidas').hidden = false;
}

function mostrarConfianza(confianza) {
    if (!confianza) return;
    $('confAlta').style.width = confianza.alta + '%';
    $('confMedia').style.width = confianza.media + '%';
    $('confBaja').style.width = confianza.baja + '%';
    $('confianzaTexto').textContent = `Del costo directo: ${numero(confianza.alta, 0)} % con precio verificado en Santa Cruz, `
        + `${numero(confianza.media, 0)} % estimado y ${numero(confianza.baja, 0)} % sin verificar.`;
    escribir($('confianzaBaja'), confianza.principales_sin_verificar.length
        ? 'Conviene cotizar: ' + confianza.principales_sin_verificar.join(', ') + '.' : '');
    $('bloqueConfianza').hidden = false;
}

function mostrarMercado(datos) {
    const aviso = $('avisoMercado');
    const mercado = datos.mercado;
    if (!mercado || !datos.costo_m2_usd) return;
    const rango = `USD ${numero(mercado.minimo_usd_m2, 0)}–${numero(mercado.maximo_usd_m2, 0)}/m²`;
    const textos = {
        dentro: `El costo por m² (USD ${numero(datos.costo_m2_usd, 0)}) está dentro del rango de mercado de Santa Cruz (${rango}).`,
        debajo: `El costo por m² (USD ${numero(datos.costo_m2_usd, 0)}) está por debajo del rango de mercado (${rango}). `
            + 'Ese rango incluye diseño, supervisión y terminaciones que este cálculo no cubre.',
        encima: `El costo por m² (USD ${numero(datos.costo_m2_usd, 0)}) está por encima del rango de mercado (${rango}). Revisa las medidas leídas.`,
    };
    aviso.className = 'aviso ' + mercado.estado;
    escribir(aviso, textos[mercado.estado]);
}

function mostrarTablas(datos) {
    const partidas = $('partidasCuerpo');
    for (const partida of datos.partidas) {
        const nombre = document.createElement('span');
        nombre.textContent = partida.nombre;
        const fuente = document.createElement('small');
        fuente.textContent = partida.fuente || '';
        const celda = document.createDocumentFragment();
        celda.append(nombre, fuente);
        fila(partidas, [celda, `${numero(partida.cantidad)} ${partida.unidad}`, bolivianos(partida.precio_unitario), bolivianos(partida.subtotal)]);
    }
    $('detallePartidas').hidden = !datos.partidas.length;

    const cuerpo = $('detalleCuerpo');
    let categoria = null;
    for (const item of datos.detalle) {
        if (item.categoria !== categoria) {
            categoria = item.categoria;
            filaCategoria(cuerpo, categoria);
        }
        const nombre = document.createDocumentFragment();
        nombre.append(item.nombre);
        if (item.confianza) {
            const sello = document.createElement('span');
            sello.className = 'sello sello-' + item.confianza;
            sello.textContent = item.confianza;
            sello.title = item.fuente ? `${item.fuente}${item.fecha_precio ? ', ' + fechaLarga(item.fecha_precio) : ''}` : '';
            nombre.append(sello);
        }
        if (item.fuente) {
            const fuente = document.createElement('small');
            fuente.textContent = item.fuente + (item.fecha_precio ? ' · ' + fechaLarga(item.fecha_precio) : '');
            nombre.append(fuente);
        }
        fila(cuerpo, [nombre, `${numero(item.cantidad)} ${item.unidad}`, bolivianos(item.precio_unitario), bolivianos(item.subtotal)]);
    }
    $('detalle').hidden = !datos.detalle.length;
}

function mostrarResultado(datos) {
    for (const clave of CATEGORIAS) {
        importes[clave].textContent = bolivianos(datos[clave] || 0);
        barras[clave].style.width = datos.total ? (100 * (datos[clave] || 0) / datos.total).toFixed(1) + '%' : '0';
    }
    importes.total.textContent = bolivianos(datos.total);
    importes.costo_m2.textContent = bolivianos(datos.costo_m2);
    escribir($('totalUsd'), datos.total_usd
        ? `≈ USD ${numero(datos.total_usd)} · USD ${numero(datos.costo_m2_usd)} por m²` : '');
    $('area').textContent = numero(datos.metricas.area_construida) + ' m²';
    $('tiempo').textContent = `${datos.tiempo} ${datos.tiempo === 1 ? 'Semana' : 'Semanas'}`;
    escribir($('jornales'), `${numero(datos.jornales, 0)} jornales`);

    const cambio = datos.tipo_cambio || {};
    $('dolar').textContent = cambio.paralelo ? bolivianos(cambio.paralelo) : 'Bs. --,--';
    escribir($('indirectosDetalle'), (datos.indirectos || [])
        .map((indirecto) => `${indirecto.nombre} ${numero(indirecto.porcentaje, 2).replace(/,00$/, '')} %: ${bolivianos(indirecto.monto)}`)
        .join(' · '));

    const partesPrecio = [];
    if (cambio.paralelo) {
        partesPrecio.push(`Dólar paralelo Bs. ${numero(cambio.paralelo)}`
            + (cambio.oficial ? `, oficial Bs. ${numero(cambio.oficial)}` : '')
            + (cambio.fuente ? ` (${cambio.fuente})` : ''));
    }
    if (cambio.desactualizado) partesPrecio.push('sin conexión: se usó la última cotización guardada');
    if (datos.precios_desde) partesPrecio.push('precios registrados desde el ' + fechaLarga(datos.precios_desde));
    escribir($('notaPrecios'), partesPrecio.join('; ') + (partesPrecio.length ? '.' : ''));
    escribir($('notaAnalisis'), `Presupuesto n.º ${datos.presupuesto_id} · catálogo ${datos.version_catalogo}`
        + (datos.desde_cache ? ' · medición reutilizada de un análisis anterior de esta misma imagen' : ''));

    mostrarMedidas(datos);
    mostrarConfianza(datos.confianza);
    mostrarMercado(datos);
    mostrarTablas(datos);
    botonImprimir.hidden = false;
}

async function analizar() {
    if (!imagen || analizando) {
        if (!imagen) mostrarEstado('Primero selecciona una imagen.', 'error');
        return;
    }
    limpiarResultado();
    bloquear(true);
    mostrarEstado('La IA está midiendo la imagen y el servidor calcula el presupuesto…', 'cargando');
    const formulario = new FormData();
    formulario.append('file', imagen);
    try {
        const respuesta = await fetch('/analizar', { method: 'POST', body: formulario });
        let datos = null;
        try {
            datos = await respuesta.json();
        } catch {
            datos = null;
        }
        if (!respuesta.ok || !datos || datos.error) {
            throw new Error((datos && datos.error) || `El servidor respondió con un error (${respuesta.status}).`);
        }
        mostrarResultado(datos);
        mostrarEstado('Presupuesto listo.', 'exito');
    } catch (problema) {
        limpiarResultado();
        mostrarEstado(problema.message === 'Failed to fetch' ? 'No se pudo conectar con el servidor.' : problema.message, 'error');
    } finally {
        bloquear(false);
    }
}

fileInput.addEventListener('change', () => seleccionarImagen(fileInput.files[0]));
boton.addEventListener('click', analizar);
botonImprimir.addEventListener('click', () => {
    for (const id of ['detallePartidas', 'detalle']) $(id).open = true;
    window.print();
});
for (const evento of ['dragenter', 'dragover']) {
    dropZone.addEventListener(evento, (e) => {
        e.preventDefault();
        if (!analizando) dropZone.classList.add('arrastrando');
    });
}
for (const evento of ['dragleave', 'drop']) {
    dropZone.addEventListener(evento, (e) => {
        e.preventDefault();
        dropZone.classList.remove('arrastrando');
    });
}
dropZone.addEventListener('drop', (e) => seleccionarImagen(e.dataTransfer.files[0]));
limpiarResultado();
