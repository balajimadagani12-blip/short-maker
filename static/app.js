
const $ = id => document.getElementById(id);

let tab = "link";
let timer;

document.querySelectorAll("nav button").forEach(button => {
    button.onclick = () => {
        tab = button.dataset.tab;

        document.querySelectorAll("nav button").forEach(item => {
            item.classList.toggle("active", item === button);
        });

        $("link").hidden = tab !== "link";
        $("upload").hidden = tab !== "upload";
    };
});

$("file").onchange = () => {
    $("fname").textContent =
        $("file").files[0]?.name || "Choose video";
};

$("check").onclick = async () => {
    try {
        const response = await fetch("/api/youtube-info", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({url: $("url").value})
        });

        const data = await response.json();

        $("info").textContent = response.ok
            ? `${data.title} · ${data.author}. ${data.note}`
            : data.error;

    } catch (error) {
        $("info").textContent = error.message;
    }
};

function addLink(parent, url, label) {
    const link = document.createElement("a");
    link.href = url;
    link.textContent = label;
    link.style.marginRight = "14px";
    parent.append(link);
}

function showResults(clips) {
    $("results").replaceChildren();

    clips.forEach(clip => {
        const card = document.createElement("article");

        const title = document.createElement("h3");
        title.textContent = `${clip.name} · ${clip.duration}s`;
        card.append(title);

        const video = document.createElement("video");
        video.controls = true;
        video.playsInline = true;
        video.preload = "metadata";
        video.src = clip.preview_url;

        if (clip.vtt_url) {
            const track = document.createElement("track");
            track.kind = "subtitles";
            track.label = "Automatic captions";
            track.srclang = clip.caption_language || "en";
            track.src = clip.vtt_url;
            video.append(track);
        }

        video.style.width = "100%";
        video.style.maxWidth = "360px";
        card.append(video);

        const links = document.createElement("p");

        addLink(links, clip.url, "Download MP4");

        if (clip.srt_url) {
            addLink(links, clip.srt_url, "Download SRT");
        }

        if (clip.vtt_url) {
            addLink(links, clip.vtt_url, "Download VTT");
        }

        card.append(links);
        $("results").append(card);
    });
}

$("go").onclick = async () => {
    const file = $("file").files[0];

    if (!file) {
        $("status").textContent =
            "Choose an authorized video file first.";
        return;
    }

    if (file.size > 250 * 1024 * 1024) {
        $("status").textContent = "File is larger than 250 MB.";
        return;
    }

    clearInterval(timer);
    $("go").disabled = true;
    $("results").replaceChildren();
    $("status").textContent = "Uploading...";
    $("progress").style.width = "0%";

    const form = new FormData();
    form.append("video", file);
    form.append("clip_length", $("len").value);

    if ($("captions").checked) {
        form.append("captions", "on");
    }

    try {
        const response = await fetch("/api/create", {
            method: "POST",
            body: form
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error);
        }

        timer = setInterval(() => poll(data.job), 2500);
        poll(data.job);

    } catch (error) {
        $("status").textContent = error.message;
        $("go").disabled = false;
    }
};

async function poll(job) {
    try {
        const response = await fetch("/api/jobs/" + job);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error);
        }

        $("status").textContent = data.message;
        $("progress").style.width = (data.progress || 0) + "%";

        if (data.status === "done") {
            clearInterval(timer);
            $("go").disabled = false;
            showResults(data.clips);
        }

        if (data.status === "error") {
            clearInterval(timer);
            $("go").disabled = false;
        }

    } catch (error) {
        clearInterval(timer);
        $("status").textContent = error.message;
        $("go").disabled = false;
    }
}
