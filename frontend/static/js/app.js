const TAMANO_MAXIMO_MB = 10;
const FORMATOS_PERMITIDOS = ['image/jpeg', 'image/png', 'image/webp'];

const fileInput = document.getElementById('fileInput');
const dropZone = document.getElementById('dropZone');
const vistaPrevia = document.getElementById('vistaPrevia');
const textoDropZone = document.getElementById('textoDropZone');
const boton = document.getElementById('btnAnalizar');
const estado = document.getElementById('estado');
const detalle = document.getElementById('detalle');
const detalleCuerpo = document.getElementById('detalleCuerpo');
const iconoCarga = document.getElementById('iconoCarga');
const botonImprimir = document.getElementById('btnImprimir');
const barras = {
    materiales: document.getElementById('barraMateriales'),
    mano_obra: document.getElementById('barraManoObra'),
    acabados: document.getElementById('barraAcabados'),
    instalaciones: document.getElementById('barraInstalaciones'),
    total_indirectos: document.getElementById('barraIndirectos'),
};
const importes = {
    materiales: document.getElementById('materiales'),
    mano_obra: document.getElementById('manoObra'),
    acabados: document.getElementById('acabados'),
    instalaciones: document.getElementById('instalaciones'),
    total_indirectos: document.getElementById('indirectos'),
    total: document.getElementById('total'),
    costo_m2: document.getElementById('costoM2'),
};
const totalUsd = document.getElementById('totalUsd');
const dolar = document.getElementById('dolar');
const indirectosDetalle = document.getElementById('indirectosDetalle');
const notaPrecios = document.getElementById('notaPrecios');

const TEXTO_INICIAL = textoDropZone.textContent;

let imagen = null;
let analizando = false;

const numero = (valor) => valor.toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fechaLarga = (texto) => new Date(texto.length === 10 ? texto + 'T12:00:00' : texto)
    .toLocaleDateString('es-BO', { day: 'numeric', month: 'long', year: 'numeric' });
const bolivianos = (valor) => 'Bs. ' + numero(valor);

function mostrarEstado(texto, tipo) {
    estado.textContent = texto;
    estado.className = 'estado' + (tipo ? ' ' + tipo : '');
}

function limpiarResultado() {
    for (const importe of Object.values(importes)) importe.textContent = 'Bs. --,--';
    dolar.textContent = 'Bs. --,--';
    for (const nota of [totalUsd, indirectosDetalle, notaPrecios]) {
        nota.textContent = '';
        nota.hidden = true;
    }
    document.getElementById('area').textContent = '-- m²';
    document.getElementById('tiempo').textContent = '-- Semanas';
    for (const barra of Object.values(barras)) barra.style.width = '0';
    detalleCuerpo.replaceChildren();
    detalle.hidden = true;
    detalle.open = false;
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

function mostrarResultado(datos) {
    for (const [clave, importe] of Object.entries(importes)) importe.textContent = bolivianos(datos[clave]);

    const cambio = datos.tipo_cambio;
    if (cambio) {
        dolar.textContent = bolivianos(cambio.paralelo);
        totalUsd.textContent = `≈ USD ${numero(datos.total_usd)} · USD ${numero(datos.costo_m2_usd)} por m²`;
        totalUsd.hidden = false;
    }
    if (datos.indirectos.length) {
        indirectosDetalle.textContent = datos.indirectos
            .map((indirecto) => `${indirecto.nombre} ${numero(indirecto.porcentaje)} %`)
            .join(' · ');
        indirectosDetalle.hidden = false;
    }
    const notas = [];
    if (cambio) {
        const oficial = cambio.oficial ? ` (oficial Bs. ${numero(cambio.oficial)})` : '';
        const fecha = cambio.consultado_en ? ' del ' + fechaLarga(cambio.consultado_en) : '';
        notas.push(`Dólar paralelo a Bs. ${numero(cambio.paralelo)}${oficial}, cotización${fecha} según ${cambio.fuente}.`);
        if (cambio.desactualizado) notas.push('No se pudo actualizar la cotización; se usó la última disponible.');
    }
    if (datos.precios_desde) notas.push(`El precio más antiguo del catálogo usado es del ${fechaLarga(datos.precios_desde)}.`);
    notaPrecios.textContent = notas.join(' ');
    notaPrecios.hidden = notas.length === 0;
    document.getElementById('area').textContent = numero(datos.area_m2) + ' m²';
    document.getElementById('tiempo').textContent = datos.tiempo + (datos.tiempo === 1 ? ' Semana' : ' Semanas');

    for (const [clave, barra] of Object.entries(barras)) {
        barra.style.width = datos.total > 0 ? (datos[clave] / datos.total) * 100 + '%' : '0';
    }

    detalleCuerpo.replaceChildren();
    let categoriaActual = null;
    for (const item of datos.detalle) {
        if (item.categoria !== categoriaActual) {
            categoriaActual = item.categoria;
            const fila = detalleCuerpo.insertRow();
            fila.className = 'fila-categoria';
            const celda = fila.insertCell();
            celda.colSpan = 4;
            celda.textContent = categoriaActual;
        }
        const fila = detalleCuerpo.insertRow();
        fila.insertCell().textContent = item.nombre;
        fila.insertCell().textContent = numero(item.cantidad) + ' ' + item.unidad;
        fila.insertCell().textContent = bolivianos(item.precio_unitario);
        fila.insertCell().textContent = bolivianos(item.subtotal);
    }
    detalle.hidden = false;
    botonImprimir.hidden = false;
}

async function analizar() {
    if (!imagen) {
        mostrarEstado('Primero selecciona una imagen.', 'error');
        return;
    }

    bloquear(true);
    limpiarResultado();
    mostrarEstado('Analizando la imagen con IA…');

    const formData = new FormData();
    formData.append('file', imagen);

    try {
        const respuesta = await fetch('/analizar', { method: 'POST', body: formData });
        const datos = await respuesta.json().catch(() => null);
        if (!respuesta.ok || !datos) {
            throw new Error((datos && datos.error) || 'El servidor respondió con un error inesperado.');
        }
        mostrarResultado(datos);
        mostrarEstado('Análisis completado.', 'exito');
    } catch (error) {
        console.error(error);
        const mensaje = error instanceof TypeError ? 'No se pudo conectar con el servidor.' : error.message;
        mostrarEstado(mensaje, 'error');
    } finally {
        bloquear(false);
    }
}

fileInput.addEventListener('change', () => seleccionarImagen(fileInput.files[0]));
boton.addEventListener('click', analizar);
botonImprimir.addEventListener('click', () => {
    detalle.open = true;
    window.print();
});

['dragenter', 'dragover'].forEach((evento) => dropZone.addEventListener(evento, (e) => {
    e.preventDefault();
    if (!analizando) dropZone.classList.add('arrastrando');
}));
['dragleave', 'drop'].forEach((evento) => dropZone.addEventListener(evento, (e) => {
    e.preventDefault();
    dropZone.classList.remove('arrastrando');
}));
dropZone.addEventListener('drop', (e) => seleccionarImagen(e.dataTransfer.files[0]));
